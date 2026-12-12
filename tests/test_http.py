from unittest import TestCase

from rollerbench.httpd import query_body
from rollerbench.journal.contracts import Rejected


class TestQuery(TestCase):
    def test_numbers_and_identifier_remain_distinct(self):
        self.assertEqual(query_body('station=17&after=17'), {'station': '17', 'after': 17})

    def test_duplicate_query_key_rejected(self):
        with self.assertRaises(Rejected):
            query_body('station=S&station=T')

    def test_invalid_number_rejected(self):
        with self.assertRaises(Rejected):
            query_body('count=2.5')

    def test_page_cursor_depends_on_operation(self):
        self.assertEqual(query_body('after=410&limit=2', 'events'), {'after': 410, 'limit': 2})
        self.assertEqual(query_body('after=410&limit=2', 'queue'), {'after': '410', 'limit': 2})

    def test_valid_range_accepts_signed_numbers(self):
        self.assertEqual(query_body('minimum=-5&maximum=0', 'detent-range'),
                         {'minimum': -5, 'maximum': 0})
        self.assertEqual(query_body('target=3', 'approved-card'), {'target': 3})

    def test_route_directory_lists_mutating_and_array_requests_as_post_only(self):
        from rollerbench.httpd import route_description
        from rollerbench.workbench import OPERATIONS

        self.assertEqual(route_description('capture', OPERATIONS['capture'])['methods'], ['POST'])
        self.assertEqual(route_description('preview', OPERATIONS['preview'])['methods'], ['POST'])
        self.assertEqual(route_description('readback', OPERATIONS['readback'])['methods'], ['GET', 'POST'])
        self.assertEqual(route_description('approved-card', OPERATIONS['approved-card'])['methods'],
                         ['POST'])
        self.assertEqual(route_description('coverage-summary',
                                           OPERATIONS['coverage-summary'])['methods'],
                         ['GET', 'POST'])
