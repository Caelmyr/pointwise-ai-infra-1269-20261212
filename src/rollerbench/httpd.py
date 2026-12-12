"""Loopback workbench transport. Each client request opens a short DB session."""
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
import sqlite3
from urllib.parse import parse_qsl, urlsplit

from .journal.contracts import Conflict, Missing, Rejected, dump, load
from .workbench import OPERATIONS, dispatch

MAX_BODY = 16 * 1024 * 1024
QUERY_NUMBERS = {'limit', 'position', 'count', 'cursor', 'width', 'first', 'last',
                 'minimum', 'maximum', 'target'}
_LENGTH = re.compile(r'[0-9]{1,10}\Z')


class TransportError(Rejected):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def query_body(query, action='events'):
    values = {}
    try:
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True,
                          max_num_fields=16, encoding='utf-8', errors='strict')
    except ValueError as error:
        raise Rejected('invalid query fields') from error
    for key, value in pairs:
        if key in values:
            raise Rejected(f'duplicate query field: {key}')
        if key in QUERY_NUMBERS or (key == 'after' and action == 'events'):
            try:
                value = int(value)
            except ValueError as error:
                raise Rejected(f'invalid query integer: {key}') from error
        values[key] = value
    return values


class Receiver(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def do_GET(self):
        self.respond('GET')

    def do_POST(self):
        self.respond('POST')

    def log_message(self, format, *args):
        return

    def respond(self, method):
        try:
            result = self.invoke(method)
            status = HTTPStatus.OK
        except TransportError as error:
            status, result = error.status, {'error': str(error)}
        except Missing as error:
            status, result = HTTPStatus.NOT_FOUND, {'error': str(error)}
        except Conflict as error:
            status, result = HTTPStatus.CONFLICT, {'error': str(error)}
        except (Rejected, ValueError, TimeoutError) as error:
            status, result = HTTPStatus.BAD_REQUEST, {'error': str(error)}
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise
            status, result = HTTPStatus.SERVICE_UNAVAILABLE, {'error': 'station store busy'}
        body = dump(result).encode('ascii')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def invoke(self, method):
        target = urlsplit(self.path)
        if method == 'GET' and target.path in {'/health', '/healthz'} and not target.query:
            return {'ready': True}
        if method == 'GET' and target.path == '/routes' and not target.query:
            return {'actions': [route_description(action, op)
                                for action, op in sorted(OPERATIONS.items())]}
        if not target.path.startswith('/v1/'):
            raise Missing('unknown resource')
        action = target.path.removeprefix('/v1/')
        operation = OPERATIONS.get(action)
        if operation is None:
            raise Missing('unknown action')
        if method == 'GET' and (operation.write or action == 'preview'):
            raise TransportError(HTTPStatus.METHOD_NOT_ALLOWED, 'use POST for this action')
        if method == 'POST' and target.query:
            raise Rejected('POST arguments belong in the JSON body')
        payload = query_body(target.query, action) if method == 'GET' else self.request_body()
        return dispatch(self.server.store, action, payload)

    def request_body(self):
        if self.headers.get('Transfer-Encoding'):
            raise TransportError(HTTPStatus.BAD_REQUEST, 'send a fixed-length JSON body')
        headers = self.headers.get_all('Content-Length', [])
        if len(headers) != 1 or not _LENGTH.fullmatch(headers[0]):
            raise TransportError(HTTPStatus.LENGTH_REQUIRED, 'a single Content-Length is required')
        length = int(headers[0])
        if length > MAX_BODY:
            raise TransportError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, 'request body too large')
        if self.headers.get_content_type() != 'application/json':
            raise TransportError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, 'send application/json')
        data = self.rfile.read(length)
        if len(data) != length:
            raise Rejected('truncated request body')
        return load(data.decode('utf-8'))


def route_description(action, operation):
    return {'path': f'/v1/{action}', 'required': list(operation.required),
            'optional': list(operation.optional),
            'methods': ['POST'] if operation.write or action == 'preview' else ['GET', 'POST']}


def serve(store, host, port):
    with ThreadingHTTPServer((host, port), Receiver) as server:
        server.store = store
        print(dump({'listening': list(server.server_address)}), flush=True)
        server.serve_forever()
