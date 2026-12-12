"""Schema checks on open and short transactions per business request."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3

from .contracts import HANDOVER_TABLE, SCHEMA, SCHEMA_VERSION, Rejected


class Store:
    def __init__(self, path):
        self.path = Path(path)

    def connect(self):
        connection = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _version(connection):
        return connection.execute('PRAGMA user_version').fetchone()[0]

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = self.connect()
        try:
            if self._version(connection) == SCHEMA_VERSION:
                return
            connection.execute('BEGIN IMMEDIATE')
            version = self._version(connection)
            if version == 0:
                for statement in SCHEMA:
                    connection.execute(statement)
                connection.execute(f'PRAGMA user_version = {SCHEMA_VERSION}')
            elif version == 1:
                # Old reports, witness revisions and card receipts stay untouched.
                connection.execute(HANDOVER_TABLE)
                connection.execute(f'PRAGMA user_version = {SCHEMA_VERSION}')
            elif version != SCHEMA_VERSION:
                raise Rejected(f'unsupported store version: {version}')
            connection.commit()
        finally:
            connection.close()

    @contextmanager
    def transaction(self, write=False):
        connection = self.connect()
        try:
            connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()
