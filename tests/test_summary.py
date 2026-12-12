from rollerbench.journal.contracts import Missing, Rejected

from support import Fixture, WINDOW, reading


class TestSummary(Fixture):
    def test_empty_window_does_not_issue_report(self):
        with self.assertRaises(Rejected):
            self.call('summarize', **WINDOW)
        self.assertEqual(self.call('reports', **WINDOW), [])

    def test_raw_variance_is_exact(self):
        for pair, value in enumerate((0, 0, 1)):
            self.capture(reading(f'J{pair}', value=value))
        result = self.call('summarize', **WINDOW)
        self.assertEqual(result['reading']['variance'], {'numerator': 2, 'denominator': 9})

    def test_repeat_returns_an_immutable_digest(self):
        self.capture(reading(), reading(face='back'))
        result = self.call('summarize', **WINDOW)
        self.reopen()
        self.assertEqual(self.call('summarize', **WINDOW), result)
        self.assertEqual(len(self.call('reports', **WINDOW)), 1)

    def test_old_snapshot_remains_readable(self):
        self.capture(reading())
        earlier = self.call('summarize', **WINDOW)
        self.capture(reading(face='back', value=-3))
        later = self.call('summarize', **WINDOW)
        self.assertNotEqual(earlier['report'], later['report'])
        self.assertEqual(self.call('report', key=earlier['report']), earlier)

    def test_equal_outlier_distances_break_ties_by_identity(self):
        self.capture(reading('C', value=4), reading('B', value=-4), reading('A', value=0))
        result = self.call('outliers', **WINDOW, count=2)
        self.assertEqual([item['pair'] for item in result], ['B', 'C'])

    def test_raw_instrument_groups_are_preserved(self):
        self.capture(reading(value=-4), reading(face='back', value=6, head='h2'))
        diagnostics = self.call('summarize', **WINDOW)['diagnostics']
        self.assertEqual(diagnostics['heads']['h1']['sum'], -4)
        self.assertEqual(diagnostics['faces']['back']['sum'], 6)

    def test_missing_report_has_distinct_failure(self):
        with self.assertRaises(Missing):
            self.call('report', key='f' * 64)

    def test_negative_histogram_bounds_and_face_split(self):
        self.capture(reading(value=-1), reading(face='back', value=-2), reading('J2', value=1))
        bars = self.call('chart', **WINDOW, width=2)
        self.assertEqual(bars, [
            {'begin': -2, 'end': 0, 'faces': {'mark': 1, 'back': 1}},
            {'begin': 0, 'end': 2, 'faces': {'mark': 1, 'back': 0}},
        ])

    def test_compare_displays_a_new_reading_head(self):
        self.capture(reading(value=1))
        first = self.call('summarize', **WINDOW)
        self.capture(reading(face='back', value=2, head='h2'))
        next_report = self.call('summarize', **WINDOW)
        diff = self.call('compare-reports', baseline=first['report'], current=next_report['report'])
        self.assertEqual(diff['pooled']['mean_change'], {'numerator': 1, 'denominator': 2})
        self.assertEqual(diff['heads']['h2'], {'before_count': 0, 'after_count': 1, 'mean_change': None})

    def test_corrupt_report_cannot_be_used_as_an_issued_summary(self):
        self.capture(reading())
        result = self.call('summarize', **WINDOW)
        with self.store.transaction(write=True) as db:
            db.execute("UPDATE report SET document='{}' WHERE digest=?", (result['report'],))
        with self.assertRaisesRegex(Rejected, 'checksum'):
            self.call('report', key=result['report'])
