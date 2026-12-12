from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rollerbench.journal.contracts import Conflict, Missing, Rejected
from rollerbench.journal.service import Store
from rollerbench.workbench import dispatch

from support import BAY, SPEC, WINDOW, Fixture, reading, slip


class TestHandover(Fixture):
    def setUp(self):
        super().setUp()
        self.mount()

    def evidence(self, *pairs):
        for name, mark, back, decision in pairs:
            self.pair(name, mark, back)
            if decision != 'verified':
                self.witness(slip(name, 'back', revision=2, decision=decision, observer='o2'))

    def test_goal_is_mean_error_and_relative_move_is_derived(self):
        self.evidence(('J1', 7, 1, 'verified'), ('J2', 8, 2, 'verified'),
                      ('A1', 24, 0, 'verified'))
        report = self.call('summarize', **WINDOW)
        handover = self.call('report-card', **BAY, card='job', report=report['report'])['handover']
        self.assertEqual(handover['target'], {'numerator': 6, 'denominator': 1})
        self.assertEqual(handover['evidence']['pairs'], 3)
        result = self.apply('job')
        self.assertEqual(result['movement'], {'before': 0, 'delta': 6, 'after': 6, 'minutes': 2})
        self.assertEqual(result['evidence']['pairs'], 3)
        self.assertEqual(result['residual'], {'numerator': 0, 'denominator': 1})
        self.assertEqual(result['position']['installed'], 6)
        self.assertTrue(result['within_tolerance'])
        self.assertEqual(self.call('verify-receipt', station='S', card='job')['consistent'], True)

    def test_within_tolerance_keeps_part_without_downtime(self):
        self.evidence(('J1', 4, 2, 'verified'))  # target 1
        report = self.call('summarize', **WINDOW)
        # legacy manual card installed at detent 2 first
        self.prepare('legacy', 2)
        self.apply('legacy')
        minutes = self.readback()['minutes']
        self.call('report-card', **BAY, card='keep', report=report['report'])
        result = self.apply('keep')
        self.assertEqual(result['movement'], {'before': 2, 'delta': 0, 'after': 2, 'minutes': 0})
        self.assertEqual(result['residual'], {'numerator': -1, 'denominator': 1})
        self.assertEqual(self.readback()['minutes'], minutes)
        self.assertTrue(result['within_tolerance'])

    def test_outside_tolerance_refits_to_nearest_detent(self):
        self.evidence(('J1', 8, 2, 'verified'))  # target 3
        self.prepare('legacy', 6)
        self.apply('legacy')
        report = self.call('summarize', **WINDOW)
        self.call('report-card', **BAY, card='job', report=report['report'])
        receipt = self.apply('job')
        self.assertEqual(receipt['movement'], {'before': 6, 'delta': -3, 'after': 3, 'minutes': 2})
        self.assertEqual(receipt['residual'], {'numerator': 0, 'denominator': 1})

    def test_refit_policy_always_moves_even_when_inside(self):
        self.evidence(('J1', 4, 2, 'verified'))  # target 1
        report = self.call('summarize', **WINDOW)
        self.prepare('legacy', 2)
        self.apply('legacy')
        self.call('report-card', **BAY, card='job', report=report['report'],
                  policy='refit-to-nearest')
        receipt = self.apply('job')
        self.assertEqual(receipt['movement']['after'], 1)
        self.assertEqual(receipt['movement']['minutes'], 2)

    def test_unreachable_target_is_refused_without_motion(self):
        self.call('install', raw=SPEC | {'name': 'T', 'step': 4, 'tolerance': 1})
        self.call('mount', station='T', bay='east', serial='R17')
        ref = {'station': 'T', 'window': 'R17'}
        self.call('capture', **ref, blocks=[{'rows': [reading('J1', 'mark', 5, 'h1'),
                                                      reading('J1', 'back', 1, 'h1')]}])
        self.call('witness', **ref, raw=[{'pair': 'J1', 'face': 'mark', 'revision': 1,
                                          'decision': 'verified', 'observer': 'o1'},
                                         {'pair': 'J1', 'face': 'back', 'revision': 1,
                                          'decision': 'verified', 'observer': 'o1'}])
        report = self.call('summarize', **ref)
        self.assertEqual(report['demand'], {'numerator': 2, 'denominator': 1})
        with self.assertRaisesRegex(Conflict, 'cannot be met'):
            self.call('report-card', station='T', bay='east', card='job',
                      report=report['report'])
        self.assertEqual(self.call('readback', station='T', bay='east')['version'], 0)
        with self.assertRaises(Missing):
            self.call('card', station='T', card='job')

    def test_zero_delta_handover_receipt_keeps_zero_minutes(self):
        self.pair('J1', 0, 0)
        report = self.call('summarize', **WINDOW)
        self.call('report-card', **BAY, card='check', report=report['report'])
        result = self.apply('check')
        self.assertEqual(result['movement']['minutes'], 0)
        self.assertEqual(result['position']['version'], 1)
        self.assertEqual(self.call('verify-receipt', station='S', card='check')['consistent'], True)

    def test_approved_target_entry_point_is_bound_to_station_and_roller(self):
        north = {'station': 'S', 'bay': 'north'}
        self.call('mount', **north, serial='R18')
        view = self.call('approved-card', **north, card='a1', target=3, approval='lead')
        self.assertEqual(view['handover']['kind'], 'approved')
        self.assertEqual(view['handover']['evidence']['serial'], 'R18')
        receipt = self.apply('a1')
        self.assertEqual(receipt['movement']['after'], 3)
        self.assertEqual(receipt['evidence']['source'], 'approved')
        self.assertEqual(receipt['evidence']['approval'], 'lead')
        with self.assertRaises(Rejected):
            self.call('approved-card', **north, card='a2', target=3, approval='lead',
                      policy='bogus')

    def test_approved_target_refuses_a_different_roller(self):
        view = self.call('approved-card', **BAY, card='a1', target=3, approval='lead')
        self.assertEqual(view['handover']['evidence']['serial'], 'R17')
        north = {'station': 'S', 'bay': 'north'}
        self.call('mount', **north, serial='R18')
        # A card number belongs to its bay; asking for another bay is a different request.
        with self.assertRaises(Conflict):
            self.call('approved-card', **north, card='a1', target=3, approval='lead')


class TestStaleHandover(Fixture):
    def setUp(self):
        super().setUp()
        self.mount()
        self.pair('J1', 4, 2)  # target 1

    def test_evidence_correction_between_prepare_and_execute_refuses(self):
        report = self.call('summarize', **WINDOW)
        self.call('report-card', **BAY, card='job', report=report['report'])
        self.witness(slip('J1', 'back', revision=2, decision='loose', observer='o2'))
        with self.assertRaisesRegex(Conflict, 'withdrawn'):
            self.apply('job')
        self.assertEqual(self.readback()['version'], 0)
        self.assertIsNone(self.call('card', station='S', card='job')['receipt'])
        events = self.call('events', station='S')['events']
        self.assertNotIn('rack-motion', [event['kind'] for event in events])
        # Once the single pair is withdrawn no summary can be issued at all.
        with self.assertRaises(Rejected):
            self.call('summarize', **WINDOW)

    def test_rack_moved_by_another_card_refuses_stale_handover(self):
        report = self.call('summarize', **WINDOW)
        self.call('report-card', **BAY, card='job', report=report['report'])
        self.prepare('shift', 2)
        self.apply('shift')
        with self.assertRaisesRegex(Conflict, 'rack has moved'):
            self.apply('job')
        # The prepared goal is re-evaluated: 1 is now within tolerance of 2, so a
        # re-prepare of the same number is safe and keeps the part in place.
        self.call('report-card', **BAY, card='job2', report=report['report'])
        receipt = self.apply('job2')
        self.assertEqual(receipt['movement']['delta'], 0)
        self.assertEqual(self.readback()['installed'], 2)

    def test_issued_card_documents_survive_reprepare(self):
        report = self.call('summarize', **WINDOW)
        first = self.call('report-card', **BAY, card='job', report=report['report'])
        self.prepare('shift', 3)
        self.apply('shift')
        second = self.call('report-card', **BAY, card='job3', report=report['report'])
        issued = [event for event in self.call('events', station='S')['events']
                  if event['kind'] == 'card-issued' and event['details']['source'] in
                  ('summary', 'approved')]
        self.assertEqual([event['details']['card'] for event in issued], ['job', 'job3'])
        self.assertEqual(first['handover']['target'], second['handover']['target'])

    def test_two_processes_prepare_and_execute_with_idempotent_restart(self):
        self.pair('J2', 6, 0)  # mean target is (1 + 3) / 2 = 2, outside tolerance
        report = self.call('summarize', **WINDOW)
        path = self.path
        writer = Store(path)
        writer.initialize()
        dispatch(writer, 'report-card', {'station': 'S', 'bay': 'east', 'card': 'job',
                                         'report': report['report']})
        # A second process opens the same ledger after the card was prepared.
        reader = Store(path)
        reader.initialize()
        receipt = dispatch(reader, 'execute', {'station': 'S', 'card': 'job'})
        reopened = Store(path)
        reopened.initialize()
        retry = dispatch(reopened, 'execute', {'station': 'S', 'card': 'job'})
        self.assertEqual(retry, receipt)
        position = dispatch(reopened, 'readback', {'station': 'S', 'bay': 'east'})
        self.assertEqual(position['installed'], 2)
        self.assertEqual(position['minutes'], 2)


class TestFractionalTarget(Fixture):
    def setUp(self):
        super().setUp()
        self.mount()

    def test_rational_mean_is_kept_exact_and_rounded_only_at_motion(self):
        # Two pairs: J1 offset 3, J2 offset 4 -> mean 7/2, not a whole detent.
        self.pair('J1', 7, 1)
        self.pair('J2', 8, 0)
        report = self.call('summarize', **WINDOW)
        self.assertEqual(report['demand'], {'numerator': 7, 'denominator': 2})
        prepared = self.call('report-card', **BAY, card='job', report=report['report'])
        self.assertEqual(prepared['handover']['target'], {'numerator': 7, 'denominator': 2})
        receipt = self.apply('job')
        # 7/2 is equidistant from 3 and 4; ties choose the detent nearer the origin.
        self.assertEqual(receipt['movement']['after'], 3)
        self.assertEqual(receipt['residual'], {'numerator': 1, 'denominator': 2})
        self.assertEqual(receipt['target'], {'numerator': 7, 'denominator': 2})
        self.assertTrue(receipt['within_tolerance'])


class TestConcurrency(Fixture):
    def setUp(self):
        super().setUp()
        self.mount()

    def test_parallel_handover_execution_moves_once(self):
        from concurrent.futures import ThreadPoolExecutor
        self.pair('J1', 8, 2)  # target 3, outside tolerance at detent 0
        report = self.call('summarize', **WINDOW)
        self.call('report-card', **BAY, card='job', report=report['report'])
        with ThreadPoolExecutor(max_workers=2) as workers:
            receipts = list(workers.map(self.apply, ['job', 'job']))
        self.assertEqual(receipts[0], receipts[1])
        self.assertEqual(self.readback()['installed'], 3)
        self.assertEqual(self.readback()['minutes'], 2)
        self.assertEqual(self.readback()['version'], 1)

    def test_legacy_manual_receipts_keep_their_shape(self):
        self.prepare('legacy', 2)
        receipt = self.apply('legacy')
        self.assertEqual(set(receipt), {'card', 'source', 'report', 'movement', 'position',
                                        'sequence'})
        self.assertEqual(receipt['source'], 'manual')
        self.assertIsNone(receipt['report'])
        self.assertEqual(receipt['movement'], {'before': 0, 'delta': 2, 'after': 2, 'minutes': 2})
