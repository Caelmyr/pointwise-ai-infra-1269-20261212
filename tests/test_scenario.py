from unittest import TestCase

from rollerbench.scenarios import handover


class TestHandoverScenario(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = handover()

    def test_correction_changes_exactly_the_corrected_pair(self):
        self.assertEqual(self.result['before_correction']['demand'], '6/1')
        self.assertEqual(self.result['before_correction']['carrier'], '7/1')
        self.assertEqual(self.result['correction']['changed'][0]['pair'], 'A1')
        self.assertEqual(self.result['correction']['changed'][0]['face'], 'back')
        self.assertEqual(self.result['after_correction']['demand'], '3/1')
        self.assertEqual(self.result['after_correction']['count'], 2)
        self.assertEqual(self.result['after_correction']['pairs'], {'J1': '3/1', 'J2': '3/1'})

    def test_old_report_and_legacy_card_keep_their_meaning(self):
        self.assertTrue(self.result['old_report_still_readable'])
        self.assertEqual(self.result['legacy_card'], {'receipt': {'before': 0, 'delta': 2,
                                                                  'after': 2, 'minutes': 2},
                                                      'installed': 2})

    def test_keep_policy_leaves_part_in_place_with_a_residual(self):
        handover = self.result['handover']
        self.assertEqual(handover['prepared_target'], {'numerator': 3, 'denominator': 1})
        self.assertEqual(handover['movement'], {'before': 2, 'delta': 0, 'after': 2, 'minutes': 0})
        self.assertEqual(handover['residual'], '1/1')
        self.assertTrue(handover['within_tolerance'])
        self.assertTrue(handover['audit']['consistent'])

    def test_refit_policy_moves_to_the_nearest_detent(self):
        refit = self.result['refit_policy']
        self.assertEqual(refit['policy'], 'refit-to-nearest')
        self.assertEqual(refit['movement'], {'before': 2, 'delta': 1, 'after': 3, 'minutes': 2})
        self.assertEqual(refit['residual'], '0/1')

    def test_approved_target_runs_independently_on_the_other_bay(self):
        approved = self.result['approved_target']
        self.assertEqual(approved['source'], 'approved')
        self.assertEqual(approved['movement'], {'before': 0, 'delta': 3, 'after': 3, 'minutes': 2})
        self.assertEqual(approved['residual'], '0/1')

    def test_pending_card_crosses_a_correction_and_a_restart(self):
        stale = self.result['stale_pending']
        self.assertTrue(stale['decision']['refused'])
        self.assertIn('changed', stale['decision']['reason'])
        self.assertFalse(stale['acknowledged'])
        self.assertEqual(stale['readback']['installed'], 2)
        self.assertEqual(stale['readback']['minutes'], 2)
