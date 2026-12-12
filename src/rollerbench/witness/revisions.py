"""Normalize observer submissions and distinguish absent from rejected proof."""
from collections import Counter

from rollerbench.journal.contracts import Conflict, array, digest
from rollerbench.station.service import require_observer

from .contracts import DECISIONS, Decision, MAX_WITNESSES


def normalize(station, raw):
    revisions = {}
    values = array(raw, 'decisions', MAX_WITNESSES)
    for item in values:
        decision = Decision.parse(item)
        require_observer(station, decision.observer)
        prior = revisions.setdefault(decision.revision_key, decision)
        if decision != prior:
            raise Conflict(f'contradictory witness revision: {decision.revision_key}')
    return [revisions[key] for key in sorted(revisions)], len(values)


def latest(history):
    active = {}
    for item in history:
        prior = active.get(item.slot)
        if prior is None or prior.revision < item.revision:
            active[item.slot] = item
        elif prior.revision == item.revision and prior != item:
            raise Conflict(f'contradictory witness revision: {item.revision_key}')
    return active


def coverage(readings, decisions):
    recorded = {row.key for row in readings}
    matched = Counter()
    unmatched = []
    for key, item in sorted(decisions.items()):
        if key in recorded:
            matched[item.decision] += 1
        else:
            unmatched.append(item.document())
    absent = sum(key not in decisions for key in recorded)
    snapshot = [item.document() for _, item in sorted(decisions.items())]
    return {'matched': {key: matched[key] for key in DECISIONS}, 'absent': absent,
            'ahead_of_capture': unmatched, 'digest': digest(snapshot)}


def changes(previous, current):
    outcomes = []
    for key in sorted(set(previous) | set(current)):
        before, after = previous.get(key), current.get(key)
        if before != after:
            outcomes.append({'pair': key[0], 'face': key[1],
                             'before': before.document() if before else None,
                             'after': after.document() if after else None})
    return outcomes



def revision_span(revisions):
    if not revisions:
        return {'minimum': None, 'maximum': None, 'unique_slots': 0, 'count': 0}
    ids = [item.revision for item in revisions]
    return {'minimum': min(ids), 'maximum': max(ids),
            'unique_slots': len({item.slot for item in revisions}), 'count': len(ids)}
