from rollerbench.journal.contracts import Conflict, Missing, Rejected
from rollerbench.station.contracts import Station
from rollerbench.station.service import closest_detent, plan_move

from support import Fixture, SPEC


class TestStation(Fixture):
    def test_reordered_head_roster_reuses_installation(self):
        fresh = self.call('install', raw=SPEC | {'heads': ['h1', 'h2']})
        self.assertEqual(self.call('stations'), [fresh])
        self.assertEqual(len(self.call('events', station='S')['events']), 1)

    def test_installation_change_rejects(self):
        with self.assertRaises(Conflict):
            self.call('install', raw=SPEC | {'travel': 10})
        self.assertEqual(self.call('stations')[0]['travel'], 20)

    def test_duplicate_heads_reject(self):
        with self.assertRaises(Rejected):
            Station.parse(SPEC | {'heads': ['h1', 'h1']})

    def test_integer_boolean_is_invalid(self):
        with self.assertRaises(Rejected):
            Station.parse(SPEC | {'step': True})

    def test_asymmetric_travel_from_installed_position(self):
        state = self.call('limits', name='S', position=-4)['envelope']
        self.assertEqual((state['negative_delta'], state['positive_delta']), (-16, 24))

    def test_off_detent_and_excess_travel_reject(self):
        spec = Station.parse(SPEC | {'step': 4})
        for before, delta in [(0, 1), (20, 4)]:
            with self.subTest(before=before, delta=delta), self.assertRaises(Rejected):
                plan_move(spec, before, delta)

    def test_closest_detent_uses_ties_towards_origin(self):
        spec = Station.parse(SPEC | {'step': 4})
        self.assertEqual([closest_detent(spec, x) for x in [-50, -6, 5, 7, 50]], [-20, -4, 4, 8, 20])

    def test_limits_require_station(self):
        with self.assertRaises(Missing):
            self.call('limits', name='new', position=0)

    def test_stroke_preview_reports_first_invalid_waypoint(self):
        result = self.call('preview', name='S', position=12, deltas=[-3, 4, 10, -2])
        self.assertEqual([move['after'] for move in result['moves']], [9, 13])
        self.assertEqual((result['finished'], result['stop_index'], result['installed'], result['minutes']),
                         (False, 2, 13, 4))

    def test_range_counts_only_legal_detents_on_each_side_of_zero(self):
        self.call('install', raw=SPEC | {'name': 'T', 'step': 4})
        view = self.call('detent-range', name='T', position=-4, minimum=-7, maximum=3)
        self.assertEqual(view, {'count': 2, 'first': -4, 'last': 0, 'current_in_range': True})
        empty = self.call('detent-range', name='T', position=0, minimum=5, maximum=7)
        self.assertEqual(empty['count'], 0)
        self.assertIsNone(empty['first'])
