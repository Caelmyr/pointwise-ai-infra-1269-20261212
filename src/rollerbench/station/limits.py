"""Fixture envelope used by the station, card desk, and physical rack."""
from dataclasses import dataclass

from rollerbench.journal.contracts import Rejected, integer


@dataclass(frozen=True)
class Move:
    before: int
    delta: int
    after: int
    minutes: int

    def document(self):
        return {'before': self.before, 'delta': self.delta,
                'after': self.after, 'minutes': self.minutes}


def plan_move(station, before, delta):
    before = integer(before, 'installed', -station.travel, station.travel)
    delta = integer(delta, 'delta', -2 * station.travel, 2 * station.travel)
    if before % station.step or delta % station.step:
        raise Rejected('installed and delta must land on the station detents')
    after = before + delta
    if abs(after) > station.travel:
        raise Rejected('movement exceeds fixture travel')
    return Move(before, delta, after, station.refit_minutes if delta else 0)


def require_head(station, name):
    if name not in station.heads:
        raise Rejected(f'unknown reading head: {name}')


def require_observer(station, name):
    if name not in station.observers:
        raise Rejected(f'unknown witness observer: {name}')


def envelope(station, position):
    current = plan_move(station, position, 0).after
    return {'installed': current, 'negative_delta': -station.travel - current,
            'positive_delta': station.travel - current, 'step': station.step}


def closest_detent(station, demand):
    demand = integer(demand, 'demand', -2**31, 2**31 - 1)
    magnitude = min(abs(demand), station.travel)
    low, residue = divmod(magnitude, station.step)
    rounded = (low + (2 * residue > station.step)) * station.step
    return rounded if demand >= 0 else -rounded


def travel_preview(station, position, requested):
    """Dry-run an ordered maintenance stroke, stopping at the first bad waypoint."""
    current = plan_move(station, position, 0).after
    moves = []
    minutes = 0
    for index, delta in enumerate(requested):
        try:
            movement = plan_move(station, current, delta)
        except Rejected as error:
            return {'moves': moves, 'finished': False, 'stop_index': index,
                    'stop_reason': str(error), 'installed': current, 'minutes': minutes}
        current = movement.after
        minutes += movement.minutes
        moves.append(dict(movement.document(), index=index))
    return {'moves': moves, 'finished': True, 'stop_index': None,
            'stop_reason': None, 'installed': current, 'minutes': minutes}


def range_intersection(station, position, minimum, maximum):
    before = plan_move(station, position, 0).after
    minimum = integer(minimum, 'minimum', -2**31, 2**31 - 1)
    maximum = integer(maximum, 'maximum', -2**31, 2**31 - 1)
    if maximum < minimum:
        raise Rejected('maximum is below minimum')
    floor = max(-station.travel, minimum)
    ceiling = min(station.travel, maximum)
    lowest = -(-floor // station.step) * station.step
    highest = ceiling // station.step * station.step
    if lowest > highest:
        return {'count': 0, 'first': None, 'last': None, 'current_in_range': False}
    count = (highest - lowest) // station.step + 1
    return {'count': count, 'first': lowest, 'last': highest,
            'current_in_range': lowest <= before <= highest}



def boundaries(station):
    return {'negative': -station.travel, 'zero': 0, 'positive': station.travel,
            'detents': 2 * (station.travel // station.step) + 1,
            'tolerance': station.tolerance, 'move_minutes': station.refit_minutes}
