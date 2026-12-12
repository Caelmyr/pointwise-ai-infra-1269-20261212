from rollerbench.journal.contracts import Conflict, Rejected

from support import Fixture, WINDOW, reading, slip


class TestWitness(Fixture):
    def test_older_revision_cannot_reinstate_loose_face(self):
        self.capture(reading())
        self.witness(slip(revision=3, decision='loose'))
        after = self.witness(slip(revision=2))
        self.assertEqual((after['added'], after['changed']), (1, []))
        self.assertEqual(self.call('coverage', **WINDOW)['matched']['loose'], 1)

    def test_same_revision_across_calls_rejects_changed_observer(self):
        self.witness(slip())
        with self.assertRaises(Conflict):
            self.witness(slip(observer='o2'))
        self.assertEqual(self.call('timeline', **WINDOW, pair='J1'), [slip()])

    def test_in_batch_witness_conflict_is_atomic(self):
        with self.assertRaises(Conflict):
            self.witness(slip('J2'), slip(), slip(decision='unreadable'))
        self.assertFalse(self.call('timeline', **WINDOW, pair='J2'))

    def test_witness_may_arrive_before_capture(self):
        self.witness(slip())
        self.assertEqual(self.call('coverage', **WINDOW)['ahead_of_capture'], [slip()])
        self.capture(reading())
        view = self.call('coverage', **WINDOW)
        self.assertEqual(view['matched']['verified'], 1)
        self.assertEqual(view['ahead_of_capture'], [])

    def test_absent_face_is_not_counted_as_verified(self):
        self.capture(reading(), reading(face='back'))
        self.witness(slip())
        view = self.call('coverage', **WINDOW)
        self.assertEqual((view['absent'], view['matched']['verified']), (1, 1))

    def test_unknown_observer_rejects(self):
        with self.assertRaises(Rejected):
            self.witness(slip(observer='stranger'))

    def test_replay_does_not_append_an_event(self):
        self.witness(slip())
        self.assertEqual(self.witness(slip(), slip())['replayed'], 2)
        activity = self.call('events', station='S')['events']
        self.assertEqual([entry['kind'] for entry in activity], ['station-installed', 'witness'])

    def test_revision_change_survives_reopen(self):
        self.witness(slip(), slip(revision=2, decision='loose'))
        before = self.call('coverage', **WINDOW)
        self.reopen()
        self.assertEqual(self.call('coverage', **WINDOW), before)

    def test_historic_diff_lists_only_changed_slot(self):
        self.capture(reading(), reading(face='back'), reading('J2'))
        self.witness(slip(), slip(face='back'), slip(face='back', revision=4, decision='loose'))
        result = self.call('witness-diff', **WINDOW, first=1, last=3)
        self.assertEqual((result['changes'], result['before']), ([], result['after']))
        changed = self.call('witness-diff', **WINDOW, first=1, last=4)
        self.assertEqual(changed['changes'][0]['face'], 'back')
        self.assertEqual(changed['before']['matched']['verified'], 2)
        self.assertEqual(changed['after']['matched']['verified'], 1)
        self.assertEqual(self.call('unreviewed', **WINDOW)[0]['pair'], 'J2')

    def test_coverage_counts_old_revisions_without_renormalizing_current_ones(self):
        self.capture(reading())
        self.witness(slip(revision=4), slip(revision=2), slip(revision=1, decision='loose'))
        result = self.call('coverage', **WINDOW)
        self.assertEqual(result['revision_span'], {'minimum': 1, 'maximum': 4, 'unique_slots': 1, 'count': 3})
        self.assertEqual(result['matched']['verified'], 1)
        self.assertEqual(result['matched']['loose'], 0)

    def test_lower_revision_conflict_is_detected_even_when_superseded(self):
        self.witness(slip(), slip(revision=5, decision='loose'), slip('J2'))
        with self.assertRaises(Conflict):
            self.witness(slip(decision='unreadable'), slip('J3'))
        self.assertEqual(self.call('timeline', **WINDOW, pair='J3'), [])
        self.assertEqual(len(self.call('timeline', **WINDOW, pair='J2')), 1)
