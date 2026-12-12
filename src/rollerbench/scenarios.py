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
    rows = []
    decisions = []
    for index in range(count):
        pair = f'pass-{index:06d}'
        origin = rng.randrange(-4, 5)
        for face, signed_offset in (('mark', 3), ('back', -3)):
            rows.append({'pair': pair, 'face': face, 'reading': origin + signed_offset,
                         'head': 'h1' if index % 2 else 'h2'})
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
                for pair, value in enumerate([2, -4, 2]) for face in ('mark', 'back')]
        scans = dispatch(store, 'capture', dict(ref, blocks=blocks(rows, 5)))
        issued = dispatch(store, 'summarize', ref)
        bay = {'station': 'D1', 'bay': 'east'}
        dispatch(store, 'mount', dict(bay, serial='R-10'))
        dispatch(store, 'manual-card', dict(bay, card='exercise', delta=2))
        dispatch(store, 'execute', {'station': 'D1', 'card': 'exercise'})
        dispatch(store, 'manual-card', dict(bay, card='clear', delta=-2))
        dispatch(store, 'execute', {'station': 'D1', 'card': 'clear'})
        card = dispatch(store, 'report-card', dict(bay, card='initial', report=issued['report']))
        result = dispatch(store, 'execute', {'station': 'D1', 'card': card['card']})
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
            assert report['reading']['count'] == count * 2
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
