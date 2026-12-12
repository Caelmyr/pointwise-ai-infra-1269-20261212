"""Command-line interface for shop inputs and repeatable local checks."""
import argparse
from pathlib import Path
import sys

from .httpd import MAX_BODY, serve
from .journal.contracts import Rejected, dump, load
from .journal.service import Store
from .scenarios import demo, execute_twice, fuzz, handover, measure, prepare_only
from .workbench import OPERATIONS, dispatch


def arguments(argv):
    parser = argparse.ArgumentParser(prog='rollerbench')
    parser.add_argument('--db', default='roller.sqlite', help='calibration and card database')
    sub = parser.add_subparsers(dest='command', required=True)
    for action in OPERATIONS:
        command = sub.add_parser(action)
        request = command.add_mutually_exclusive_group()
        request.add_argument('--json', default='{}', help='JSON request object')
        request.add_argument('--file', type=Path, help='JSON request file')
    server = sub.add_parser('serve')
    server.add_argument('--host', default='127.0.0.1')
    server.add_argument('--port', type=int, default=25170)
    sub.add_parser('demo')
    bench = sub.add_parser('bench')
    bench.add_argument('--pairs', type=int, default=512)
    bench.add_argument('--repeats', type=int, default=9)
    bench.add_argument('--width', type=int, default=63)
    bench.add_argument('--seed', type=int, default=1764)
    random = sub.add_parser('fuzz')
    random.add_argument('--rounds', type=int, default=12)
    random.add_argument('--seed', type=int, default=1764)
    sub.add_parser('handover')
    prepare = sub.add_parser('prepare-only', help='first process of a two-process handover')
    prepare.add_argument('--db', default='handover.sqlite')
    apply = sub.add_parser('execute-twice', help='second process: apply then retry the same card')
    apply.add_argument('--db', default='handover.sqlite')
    return parser.parse_args(argv)


def request_body(args):
    if args.file:
        with args.file.open('rb') as stream:
            raw = stream.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise Rejected('request body too large')
        return load(raw.decode('utf-8'))
    return load(args.json)


def main(argv=None):
    args = arguments(argv)
    try:
        if args.command == 'demo':
            result = demo()
        elif args.command == 'bench':
            result = measure(args.pairs, args.repeats, args.width, args.seed)
        elif args.command == 'fuzz':
            result = fuzz(args.rounds, args.seed)
        elif args.command == 'handover':
            result = handover()
        elif args.command == 'prepare-only':
            result = prepare_only(args.db)
        elif args.command == 'execute-twice':
            result = execute_twice(args.db)
        else:
            store = Store(args.db)
            store.initialize()
            if args.command == 'serve':
                serve(store, args.host, args.port)
                return 0
            result = dispatch(store, args.command, request_body(args))
        print(dump(result))
        return 0
    except (Rejected, OSError, UnicodeError) as error:
        print(dump({'error': str(error)}), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
