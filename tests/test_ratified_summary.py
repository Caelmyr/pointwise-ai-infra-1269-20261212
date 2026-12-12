from fractions import Fraction

from rollerbench.journal.contracts import Rejected

from support import Fixture, WINDOW, reading, slip


def exact(value):
    return Fraction(value['numerator'], value['denominator'])


class TestRatifiedSummary(Fixture):
    def test_opposed_eccentricity_and_shared_carrier_offset(self):
        # J1: 7 / 1 -> offset +3, carrier +4 (shared with J2)
        # J2: 8 / 2 -> offset +3
        # A1: 24 / 0 -> offset +12, carrier +12
        self.pair('J1', 7, 1)
        self.pair('J2', 8, 2)
        self.pair('A1', 24, 0)
        report = self.call('summarize', **WINDOW)
        self.assertEqual(exact(report['demand']), Fraction(6))
        self.assertEqual(exact(report['carrier']), Fraction(7))
        per_pair = {item['pair']: exact(item['offset']) for item in report['pairs']}
        self.assertEqual(per_pair, {'J1': Fraction(3), 'J2': Fraction(3), 'A1': Fraction(12)})
        carriers = {item['pair']: exact(item['carrier']) for item in report['pairs']}
        self.assertEqual(carriers, {'J1': Fraction(4), 'J2': Fraction(5), 'A1': Fraction(12)})

    def test_fixture_offset_only_shows_as_shared_reading(self):
        self.pair('J1', 5, 5)
        report = self.call('summarize', **WINDOW)
        self.assertEqual(exact(report['demand']), Fraction(0))
        self.assertEqual(report['demand'], {'numerator': 0, 'denominator': 1})

    def test_fractional_means_stay_exact(self):
        self.pair('J1', 3, 0)
        self.pair('J2', 4, 0)
        report = self.call('summarize', **WINDOW)
        self.assertEqual(report['demand'], {'numerator': 7, 'denominator': 4})

    def test_pair_needs_both_faces(self):
        self.capture(reading('J1', 'mark', 4))
        self.witness(slip('J1', 'mark'))
        with self.assertRaises(Rejected):
            self.call('summarize', **WINDOW)
        self.assertEqual(self.call('coverage-summary', **WINDOW)['pairs'], 1)

    def test_pair_needs_one_reading_head_on_both_faces(self):
        self.capture(reading('J1', 'mark', 4, 'h1'), reading('J1', 'back', -4, 'h2'))
        self.witness(slip('J1', 'mark'), slip('J1', 'back'))
        with self.assertRaises(Rejected):
            self.call('summarize', **WINDOW)

    def test_pair_needs_current_verified_witness_on_both_faces(self):
        self.capture(reading('J2', 'mark', 4), reading('J2', 'back', 0))
        self.witness(slip('J2', 'mark'))
        with self.assertRaises(Rejected):
            self.call('summarize', **WINDOW)

    def test_loose_correction_withdraws_the_pair_and_changes_the_report(self):
        self.pair('J1', 7, 1)
        self.pair('J2', 8, 2)
        self.pair('A1', 24, 0)
        before = self.call('summarize', **WINDOW)
        self.assertEqual(exact(before['demand']), Fraction(6))
        self.witness(slip('A1', 'back', revision=2, decision='loose', observer='o2'))
        after = self.call('summarize', **WINDOW)
        self.assertNotEqual(before['report'], after['report'])
        self.assertEqual(after['count'], 2)
        self.assertEqual(exact(after['demand']), Fraction(3))
        self.assertEqual([item['pair'] for item in after['pairs']], ['J1', 'J2'])
        # The earlier summary stays readable verbatim.
        self.assertEqual(self.call('report', key=before['report']), before)

    def test_report_records_per_pair_witness_revision_and_carrier(self):
        self.capture(reading('J1', 'mark', 7), reading('J1', 'back', 1))
        self.witness(slip('J1', 'mark', revision=1, observer='o1'),
                     slip('J1', 'back', revision=1, observer='o2'))
        report = self.call('summarize', **WINDOW)
        item = report['pairs'][0]
        self.assertEqual(item['positions'], {'mark': 7, 'back': 1})
        self.assertEqual(item['witness']['mark']['revision'], 1)
        self.assertEqual(item['witness']['back']['observer'], 'o2')
        self.assertEqual(exact(report['carrier']), Fraction(4))

    def test_mixed_head_pairs_drop_out_while_same_head_pairs_remain(self):
        self.pair('J1', 7, 1, head='h1')
        self.capture(reading('J2', 'mark', 8, 'h1'), reading('J2', 'back', 2, 'h2'))
        self.witness(slip('J2', 'mark'), slip('J2', 'back'))
        report = self.call('summarize', **WINDOW)
        self.assertEqual(report['count'], 1)
        self.assertEqual(exact(report['demand']), Fraction(3))

    def test_old_revision_never_overrides_current_one(self):
        self.pair('J1', 7, 1)
        self.witness(slip('J1', 'mark', revision=3, decision='loose'))
        self.witness(slip('J1', 'mark', revision=2))
        with self.assertRaises(Rejected):
            self.call('summarize', **WINDOW)
