"""Shared validation, deterministic JSON codecs and the store schema."""
from fractions import Fraction
from hashlib import sha256
import json
import re


class Rejected(ValueError):
    """A request violates a calibration-bench contract."""


class Missing(Rejected):
    """A named work item has not been recorded."""


class Conflict(Rejected):
    """A request disagrees with an immutable fact or current state."""


_KEY = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z')
SCHEMA_VERSION = 2
HANDOVER_TABLE = '''CREATE TABLE handover (station TEXT, card TEXT,
    kind TEXT NOT NULL, target TEXT NOT NULL, evidence TEXT NOT NULL,
    approval TEXT, policy TEXT NOT NULL, tolerance INTEGER NOT NULL,
    PRIMARY KEY (station, card)) WITHOUT ROWID'''
SCHEMA = (
    '''CREATE TABLE station (station TEXT PRIMARY KEY, spec TEXT NOT NULL)''',
    '''CREATE TABLE scan (station TEXT, window TEXT, pair TEXT, face TEXT,
        reading INTEGER NOT NULL, head TEXT NOT NULL,
        PRIMARY KEY (station, window, pair, face)) WITHOUT ROWID''',
    '''CREATE TABLE witness (station TEXT, window TEXT, pair TEXT, face TEXT,
        revision INTEGER, decision TEXT NOT NULL, observer TEXT NOT NULL,
        PRIMARY KEY (station, window, pair, face, revision)) WITHOUT ROWID''',
    '''CREATE TABLE report (digest TEXT PRIMARY KEY, station TEXT NOT NULL,
        window TEXT NOT NULL, document TEXT NOT NULL)''',
    '''CREATE INDEX report_window ON report(station, window, digest)''',
    '''CREATE TABLE rack (station TEXT, bay TEXT, serial TEXT NOT NULL,
        version INTEGER NOT NULL, installed INTEGER NOT NULL, minutes INTEGER NOT NULL,
        PRIMARY KEY (station, bay), UNIQUE (station, serial))''',
    '''CREATE TABLE ticket (station TEXT, card TEXT, bay TEXT NOT NULL,
        document TEXT NOT NULL, receipt TEXT, PRIMARY KEY (station, card))''',
    '''CREATE INDEX ticket_bay ON ticket(station, bay, card)''',
    '''CREATE TABLE journal (seq INTEGER PRIMARY KEY, station TEXT NOT NULL,
        kind TEXT NOT NULL, subject TEXT NOT NULL, details TEXT NOT NULL)''',
    '''CREATE INDEX journal_station ON journal(station, seq)''',
    HANDOVER_TABLE,
)


def identifier(value, name):
    if not isinstance(value, str) or not _KEY.fullmatch(value):
        raise Rejected(f'{name} must be an identifier (1–64 ASCII characters)')
    return value


def integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise Rejected(f'{name} must be an integer in [{low}, {high}]')
    return value


def fields(doc, required, optional=()):
    if not isinstance(doc, dict):
        raise Rejected('expected a JSON object')
    missing = sorted(set(required) - doc.keys())
    extra = sorted(doc.keys() - set(required) - set(optional))
    if missing or extra:
        raise Rejected(f'invalid object fields (missing={missing}, extra={extra})')
    return doc


def choice(value, name, options):
    if value not in options:
        raise Rejected(f'{name} must be one of {", ".join(options)}')
    return value


def array(value, name, maximum):
    if not isinstance(value, list) or len(value) > maximum:
        raise Rejected(f'{name} must be an array of at most {maximum} items')
    return value


def dump(value):
    return json.dumps(value, ensure_ascii=True, separators=(',', ':'), sort_keys=True, allow_nan=False)


def _unique_members(items):
    doc = {}
    for key, value in items:
        if key in doc:
            raise Rejected(f'duplicate JSON member: {key}')
        doc[key] = value
    return doc


def _invalid_constant(token):
    raise Rejected(f'non-finite JSON number: {token}')


def load(value):
    try:
        return json.loads(value, object_pairs_hook=_unique_members, parse_constant=_invalid_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError, ValueError) as error:
        if isinstance(error, Rejected):
            raise
        raise Rejected(f'invalid JSON: {error}') from error


def digest(value):
    return sha256(dump(value).encode('ascii')).hexdigest()


def rational(value):
    exact = Fraction(value)
    return {'numerator': exact.numerator, 'denominator': exact.denominator}
