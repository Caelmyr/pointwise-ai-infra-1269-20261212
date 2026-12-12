from contextlib import contextmanager
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
import urllib.error
import urllib.request

from rollerbench.httpd import Receiver
from rollerbench.journal.service import Store
from rollerbench.station.contracts import Station

from support import SPEC


class Server(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'rack.sqlite'
        self.store = Store(self.path)
        self.store.initialize()
        from http.server import ThreadingHTTPServer
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Receiver)
        self.server.store = self.store
        self.port = self.server.server_address[1]
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def request(self, action, body=None, query=''):
        url = f'http://127.0.0.1:{self.port}/v1/{action}'
        if query:
            url += '?' + query
        data = None
        method = 'POST' if body is not None else 'GET'
        if body is not None:
            data = json.dumps(body).encode()
        request = urllib.request.Request(url, data=data, method=method,
                                         headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)

    def post(self, action, body):
        return self.request(action, body)

    def get(self, action, query):
        return self.request(action, None, query)


class TestHandoverHttp(Server):
    def full_chain(self):
        self.assertEqual(self.post('install', {'raw': SPEC})[0], 200)
        self.assertEqual(self.post('mount', {'station': 'S', 'bay': 'east',
                                             'serial': 'R17'})[0], 200)
        rows, slips = [], []
        for pair, mark, back in (('J1', 7, 1), ('J2', 8, 2), ('A1', 24, 0)):
            rows += [{'pair': pair, 'face': 'mark', 'reading': mark, 'head': 'h1'},
                     {'pair': pair, 'face': 'back', 'reading': back, 'head': 'h1'}]
            slips += [{'pair': pair, 'face': face, 'revision': 1,
                       'decision': 'verified', 'observer': 'o1'} for face in ('mark', 'back')]
        self.post('capture', {'station': 'S', 'window': 'R17',
                              'blocks': [{'rows': rows}]})
        self.post('witness', {'station': 'S', 'window': 'R17', 'raw': slips})
        status, report = self.post('summarize', {'station': 'S', 'window': 'R17'})
        self.assertEqual(status, 200)
        self.assertEqual(report['demand'], {'numerator': 6, 'denominator': 1})
        status, card = self.post('report-card', {'station': 'S', 'bay': 'east',
                                                 'card': 'job', 'report': report['report']})
        self.assertEqual(status, 200)
        self.assertEqual(card['handover']['target'], {'numerator': 6, 'denominator': 1})
        status, receipt = self.post('execute', {'station': 'S', 'card': 'job'})
        self.assertEqual(status, 200)
        self.assertEqual(receipt['movement']['after'], 6)
        self.assertEqual(receipt['residual'], {'numerator': 0, 'denominator': 1})
        status, readback = self.get('readback', 'station=S&bay=east')
        self.assertEqual(readback['installed'], 6)
        status, audit = self.get('verify-receipt', 'station=S&card=job')
        self.assertEqual(audit['consistent'], True)

    def test_http_summary_handover_and_readback(self):
        self.full_chain()

    def test_http_stale_card_refused_after_correction_and_reopen(self):
        self.post('install', {'raw': SPEC})
        self.post('mount', {'station': 'S', 'bay': 'east', 'serial': 'R17'})
        rows, slips = [], []
        for pair, mark, back in (('J1', 7, 1), ('J2', 8, 2)):
            rows += [{'pair': pair, 'face': 'mark', 'reading': mark, 'head': 'h1'},
                     {'pair': pair, 'face': 'back', 'reading': back, 'head': 'h1'}]
            slips += [{'pair': pair, 'face': face, 'revision': 1, 'decision': 'verified',
                       'observer': 'o1'} for face in ('mark', 'back')]
        self.post('capture', {'station': 'S', 'window': 'R17', 'blocks': [{'rows': rows}]})
        self.post('witness', {'station': 'S', 'window': 'R17', 'raw': slips})
        report = self.post('summarize', {'station': 'S', 'window': 'R17'})[1]
        self.post('report-card', {'station': 'S', 'bay': 'east', 'card': 'job',
                                  'report': report['report']})
        self.post('witness', {'station': 'S', 'window': 'R17', 'raw': [
            {'pair': 'J2', 'face': 'back', 'revision': 2, 'decision': 'loose',
             'observer': 'o2'}]})
        # Restart the server against the same file before replaying the card.
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.store = Store(self.path)
        self.store.initialize()
        from http.server import ThreadingHTTPServer
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Receiver)
        self.server.store = self.store
        self.port = self.server.server_address[1]
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        status, body = self.post('execute', {'station': 'S', 'card': 'job'})
        self.assertEqual(status, 409)
        self.assertIn('changed', body['error'])
        status, view = self.get('card', 'station=S&card=job')
        self.assertIsNone(view['receipt'])
        status, readback = self.get('readback', 'station=S&bay=east')
        self.assertEqual(readback['version'], 0)

    def test_http_approved_target_on_a_second_bay(self):
        self.post('install', {'raw': SPEC})
        self.post('mount', {'station': 'S', 'bay': 'south', 'serial': 'R18'})
        status, card = self.post('approved-card', {'station': 'S', 'bay': 'south',
                                                   'card': 'a1', 'target': 3,
                                                   'approval': 'lead'})
        self.assertEqual(status, 200)
        self.assertEqual(card['handover']['evidence']['serial'], 'R18')
        status, receipt = self.post('execute', {'station': 'S', 'card': 'a1'})
        self.assertEqual(status, 200)
        self.assertEqual(receipt['movement']['after'], 3)
        self.assertEqual(receipt['evidence']['source'], 'approved')

    def test_http_bad_policy_is_a_client_error(self):
        self.post('install', {'raw': SPEC})
        self.post('mount', {'station': 'S', 'bay': 'east', 'serial': 'R17'})
        status, body = self.post('approved-card', {'station': 'S', 'bay': 'east',
                                                   'card': 'a1', 'target': 3,
                                                   'approval': 'lead',
                                                   'policy': 'nope'})
        self.assertEqual(status, 400)
