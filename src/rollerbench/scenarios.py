"""Local checks and measured workloads routed through the real workbench."""
import math
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from time import perf_counter
import tracemalloc

from .journal.contracts import digest, integer
from .journal.service import Store
from .workbench import dispatch


def in_store(directory):
    store = Store(Path(directory) / 'roller.sqlite')
    store.initialize()
    dispatch(store, 'install', {'raw': {
        'name': 'D1', 'heads': ['h1', 'h2'], 'observers': ['qa'],
        'travel': 30, 'step': 1, 'tolerance': 1, 'refit_minutes': 2,
    }})
    return store


def workloads(count, rng):
    """Centred pairs whose opposed faces share one reading head per pair."""
    rows = []
    decisions = []
    for index in range(count):
        pair = f'pass-{index:06d}'
        origin = rng.randrange(-4, 5)
        head = 'h1' if index % 2 else 'h2'
        for face, signed_offset in (('mark', 3), ('back', -3)):
            rows.append({'pair': pair, 'face': face, 'reading': origin + signed_offset,
                         'head': head})
            decisions.append({'pair': pair, 'face': face, 'revision': 1,
                              'decision': 'verified', 'observer': 'qa'})
    return rows, decisions


def blocks(rows, width):
    return [{'rows': rows[index:index + width]} for index in range(0, len(rows), width)]


def demo():
    with TemporaryDirectory() as directory:
        store = in_store(directory)
        ref = {'station': 'D1', 'window': 'R-10'}
        rows = [{'pair': f'j{pair}', 'face': face, 'reading': value, 'head': 'h1'}
                for pair, value in enumerate([0, 0]) for face in ('mark', 'back')]
        scans = dispatch(store, 'capture', dict(ref, blocks=blocks(rows, 5)))
        dispatch(store, 'witness', dict(ref, raw=[
            {'pair': row['pair'], 'face': row['face'], 'revision': 1,
             'decision': 'verified', 'observer': 'qa'} for row in rows]))
        issued = dispatch(store, 'summarize', ref)
        bay = {'station': 'D1', 'bay': 'east'}
        dispatch(store, 'mount', dict(bay, serial='R-10'))
        dispatch(store, 'manual-card', dict(bay, card='exercise', delta=2))
        dispatch(store, 'execute', {'station': 'D1', 'card': 'exercise'})
        dispatch(store, 'manual-card', dict(bay, card='clear', delta=-2))
        dispatch(store, 'execute', {'station': 'D1', 'card': 'clear'})
        card = dispatch(store, 'report-card', dict(bay, card='initial', report=issued['report']))
        result = dispatch(store, 'execute', {'station': 'D1', 'card': card['card']['card']})
        reopened = Store(store.path)
        reopened.initialize()
        return {'capture': scans, 'report': issued, 'execution': result,
                'readback': dispatch(reopened, 'readback', bay)}


def measure(count, repeats, width, seed):
    integer(count, 'pairs', 1, 20_000)
    integer(repeats, 'repeats', 2, 50)
    integer(width, 'width', 10, 64)
    rows, witnesses = workloads(count, Random(seed))
    inputs = {'capture': {'station': 'D1', 'window': 'R-10', 'blocks': blocks(rows, width)},
              'witness': {'station': 'D1', 'window': 'R-10', 'raw': witnesses},
              'summarize': {'station': 'D1', 'window': 'R-10'}}
    times = []
    reference = None
    phases = {name: [] for name in inputs}
    for sample in range(repeats + 2):
        with TemporaryDirectory() as directory:
            store = in_store(directory)
            tracked = sample == repeats + 1
            if tracked:
                tracemalloc.start()
            try:
                started = perf_counter()
                inserted = dispatch(store, 'capture', inputs['capture'])
                captured = perf_counter()
                decisions = dispatch(store, 'witness', inputs['witness'])
                witnessed = perf_counter()
                report = dispatch(store, 'summarize', inputs['summarize'])
                finished = perf_counter()
                elapsed = finished - started
                if tracked:
                    _, peak = tracemalloc.get_traced_memory()
                elif sample:
                    times.append(elapsed)
                    phases['capture'].append(captured - started)
                    phases['witness'].append(witnessed - captured)
                    phases['summarize'].append(finished - witnessed)
            finally:
                if tracked:
                    tracemalloc.stop()
            assert inserted['inserted'] == decisions['added'] == count * 2
            assert report['reading_stats']['count'] == count * 2
            if reference is None:
                reference = report['report']
            assert report['report'] == reference
    tail_index = math.ceil(0.95 * repeats) - 1
    p95 = sorted(times)[tail_index]
    phase_p95 = {name: sorted(samples)[tail_index] * 1000 for name, samples in phases.items()}
    return {'pairs': count, 'rows_per_run': len(rows), 'witnesses_per_run': len(witnesses),
            'blocks_per_run': len(inputs['capture']['blocks']), 'repeats': repeats,
            'rows_per_second': len(rows) * repeats / sum(times), 'p95_ms': p95 * 1000,
            'phase_p95_ms': phase_p95, 'peak_python_bytes': peak, 'sample_ms': [t * 1000 for t in times], 'report': reference,
            'scope': 'capture+witness+summarize, timestamps without tracemalloc; peak on separate run'}


def fuzz(count, seed):
    integer(count, 'rounds', 1, 100)
    generator = Random(seed)
    details = []
    with TemporaryDirectory() as directory:
        store = in_store(directory)
        for iteration in range(count):
            rows, witnesses = workloads(generator.randrange(1, 35), generator)
            window = f'w-{iteration}'
            ref = {'station': 'D1', 'window': window}
            dispatch(store, 'capture', dict(ref, blocks=blocks(rows, 11)))
            dispatch(store, 'witness', dict(ref, raw=witnesses))
            original = dispatch(store, 'summarize', ref)
            before = dispatch(store, 'coverage', ref)
            generator.shuffle(rows)
            generator.shuffle(witnesses)
            replay = dispatch(store, 'capture', dict(ref, blocks=blocks(rows, generator.randrange(1, 16))))
            verification = dispatch(store, 'witness', dict(ref, raw=witnesses))
            assert replay['inserted'] == verification['added'] == 0
            assert dispatch(store, 'summarize', ref) == original
            assert dispatch(store, 'coverage', ref) == before
            details.append(original['report'])
    return {'rounds': count, 'seed': seed, 'digest': digest(details)}


def _handover_fixture(directory, serial='R17'):
    """The shop example: station S, one roller, matched detents and two-minute stops."""
    store = Store(Path(directory) / 'roller.sqlite')
    store.initialize()
    dispatch(store, 'install', {'raw': {
        'name': 'S', 'heads': ['h1', 'h2'], 'observers': ['o1', 'o2'],
        'travel': 20, 'step': 1, 'tolerance': 1, 'refit_minutes': 2,
    }})
    bay = {'station': 'S', 'bay': 'east'}
    dispatch(store, 'mount', dict(bay, serial=serial))
    return store, bay


def _three_pairs(store, serial='R17'):
    rows, slips = [], []
    for pair, mark, back in (('J1', 7, 1), ('J2', 8, 2), ('A1', 24, 0)):
        rows += [{'pair': pair, 'face': 'mark', 'reading': mark, 'head': 'h1'},
                 {'pair': pair, 'face': 'back', 'reading': back, 'head': 'h1'}]
        slips += [{'pair': pair, 'face': 'mark', 'revision': 1,
                   'decision': 'verified', 'observer': 'o1'},
                  {'pair': pair, 'face': 'back', 'revision': 1,
                   'decision': 'verified', 'observer': 'o1'}]
    ref = {'station': 'S', 'window': serial}
    dispatch(store, 'capture', dict(ref, blocks=[{'rows': rows}]))
    dispatch(store, 'witness', dict(ref, raw=slips))


def _fraction(value):
    return f'{value["numerator"]}/{value["denominator"]}'


def handover():
    """Before/after comparison, correction, physical read-back and stale-card restart."""
    with TemporaryDirectory() as directory:
        store, bay = _handover_fixture(directory)
        _three_pairs(store)
        ref = {'station': 'S', 'window': 'R17'}
        before = dispatch(store, 'summarize', ref)
        legacy_report = before['report']

        # Corrector: A1 back is re-witnessed as loose under a greater revision.
        correction = dispatch(store, 'witness', dict(ref, raw=[
            {'pair': 'A1', 'face': 'back', 'revision': 2,
             'decision': 'loose', 'observer': 'o2'}]))
        after = dispatch(store, 'summarize', ref)

        # Historic hand card is already installed at detent 2.
        dispatch(store, 'manual-card', dict(bay, card='legacy', delta=2))
        legacy = dispatch(store, 'execute', {'station': 'S', 'card': 'legacy'})
        prepared = dispatch(store, 'report-card', dict(bay, card='handover',
                                                       report=after['report']))
        receipt = dispatch(store, 'execute', {'station': 'S', 'card': 'handover'})
        readback = dispatch(store, 'readback', bay)
        audit = dispatch(store, 'verify-receipt', {'station': 'S', 'card': 'handover'})

        # The old report must remain readable verbatim even after the correction.
        old = dispatch(store, 'report', {'key': legacy_report})

        # Same corrected evidence, but the shop chooses a refit: a visible move.
        west = {'station': 'S', 'bay': 'west'}
        dispatch(store, 'mount', dict(west, serial='R19'))
        dispatch(store, 'manual-card', dict(west, card='legacy-w', delta=2))
        dispatch(store, 'execute', {'station': 'S', 'card': 'legacy-w'})
        dispatch(store, 'approved-card', dict(west, card='refit', target=3,
                                              approval='lead', policy='refit-to-nearest'))
        refit = dispatch(store, 'execute', {'station': 'S', 'card': 'refit'})

        # Independent approved-target check on a second, identical bay.
        south = {'station': 'S', 'bay': 'south'}
        dispatch(store, 'mount', dict(south, serial='R18'))
        approved = dispatch(store, 'approved-card', dict(south, card='approved',
                                                         target=3, approval='lead'))
        approved_receipt = dispatch(store, 'execute', {'station': 'S', 'card': 'approved'})

        # A pending card crosses a correction and a restart: it must go stale.
        _pending = dispatch(store, 'report-card', dict(bay, card='pending',
                                                       report=after['report']))
        dispatch(store, 'witness', dict(ref, raw=[
            {'pair': 'A1', 'face': 'back', 'revision': 3,
             'decision': 'verified', 'observer': 'o1'}]))
        store.initialize()
        try:
            dispatch(store, 'execute', {'station': 'S', 'card': 'pending'})
            stale = {'refused': False}
        except Exception as error:  # noqa: BLE001 - the demo reports the contract outcome
            stale = {'refused': True, 'reason': str(error)}
        final = dispatch(store, 'readback', bay)
        pending_view = dispatch(store, 'card', {'station': 'S', 'card': 'pending'})

        return {
            'before_correction': {
                'report': legacy_report, 'count': before['count'],
                'demand': _fraction(before['demand']), 'carrier': _fraction(before['carrier']),
                'pairs': {item['pair']: _fraction(item['offset']) for item in before['pairs']}},
            'correction': {'changed': correction['changed'], 'after': after['report']},
            'after_correction': {
                'report': after['report'], 'count': after['count'],
                'demand': _fraction(after['demand']), 'carrier': _fraction(after['carrier']),
                'pairs': {item['pair']: _fraction(item['offset']) for item in after['pairs']}},
            'old_report_still_readable': old['report'] == legacy_report,
            'legacy_card': {'receipt': legacy['movement'], 'installed': legacy['position']['installed']},
            'handover': {'prepared_target': prepared['handover']['target'],
                         'movement': receipt['movement'], 'evidence': receipt['evidence'],
                         'residual': _fraction(receipt['residual']),
                         'within_tolerance': receipt['within_tolerance'],
                         'readback': readback, 'audit': audit},
            'refit_policy': {'policy': refit['policy'], 'movement': refit['movement'],
                             'residual': _fraction(refit['residual']),
                             'target': _fraction(refit['target'])},
            'approved_target': {'target': approved['handover']['target'],
                                'movement': approved_receipt['movement'],
                                'source': approved_receipt['evidence']['source'],
                                'residual': _fraction(approved_receipt['residual'])},
            'stale_pending': {'decision': stale, 'readback': final,
                              'acknowledged': pending_view['receipt'] is not None},
        }


def prepare_only(path):
    """First process: install, collect evidence, issue the summary and prepare a card."""
    store = Store(Path(path))
    store.initialize()
    dispatch(store, 'install', {'raw': {
        'name': 'S', 'heads': ['h1', 'h2'], 'observers': ['o1', 'o2'],
        'travel': 20, 'step': 1, 'tolerance': 1, 'refit_minutes': 2}})
    bay = {'station': 'S', 'bay': 'east'}
    dispatch(store, 'mount', dict(bay, serial='R17'))
    _three_pairs(store)
    report = dispatch(store, 'summarize', {'station': 'S', 'window': 'R17'})
    card = dispatch(store, 'report-card', dict(bay, card='handover', report=report['report']))
    return {'report': report['report'], 'target': card['handover']['target']}


def execute_twice(path):
    """Second process: execute once, then replay the same acknowledged request."""
    first = dispatch(Store(path), 'execute', {'station': 'S', 'card': 'handover'})
    second = dispatch(Store(path), 'execute', {'station': 'S', 'card': 'handover'})
    read = dispatch(Store(path), 'readback', {'station': 'S', 'bay': 'east'})
    return {'first': first, 'replayed_identically': first == second, 'readback': read}
