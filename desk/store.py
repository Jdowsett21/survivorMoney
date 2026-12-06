import contextlib
import datetime as dt
import json
import sqlite3
from pathlib import Path


def utcnow():
    return dt.datetime.now(dt.timezone.utc).isoformat()


class Store:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, time TEXT, role TEXT, kind TEXT, payload TEXT);
        CREATE TABLE IF NOT EXISTS trials(id INTEGER PRIMARY KEY, time TEXT, symbol TEXT, strategy TEXT, params TEXT, result TEXT);
        CREATE TABLE IF NOT EXISTS jobs(key TEXT PRIMARY KEY, started TEXT, finished TEXT, error TEXT);
        CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, time TEXT, status TEXT, payload TEXT);
        ''')
        self.db.commit()

    def event(self, role, kind, payload):
        self.db.execute('INSERT INTO events(time,role,kind,payload) VALUES(?,?,?,?)',
                        (utcnow(), role, kind, json.dumps(payload, allow_nan=False)))
        self.db.commit()

    def get(self, key, default=None):
        r = self.db.execute('SELECT value FROM kv WHERE key=?', (key,)).fetchone()
        return json.loads(r[0]) if r else default

    def put(self, key, value):
        self.db.execute('INSERT OR REPLACE INTO kv VALUES(?,?)', (key, json.dumps(value, allow_nan=False)))
        self.db.commit()

    def trial(self, symbol, strategy, params):
        # Record BEFORE computing. Failures and repeated attempts remain in the denominator.
        c = self.db.execute('INSERT INTO trials(time,symbol,strategy,params) VALUES(?,?,?,?)',
                            (utcnow(), symbol, strategy, json.dumps(params)))
        self.db.commit()
        return c.lastrowid

    def finish_trial(self, trial_id, result):
        self.db.execute('UPDATE trials SET result=? WHERE id=?', (json.dumps(result, allow_nan=False), trial_id))
        self.db.commit()

    def count_trials(self):
        return self.db.execute('SELECT count(*) FROM trials').fetchone()[0]

    def events(self, limit=100):
        return [dict(r) | {'payload': json.loads(r['payload'])} for r in
                self.db.execute('SELECT * FROM events ORDER BY id DESC LIMIT ?', (limit,))]

    def snapshot(self):
        return {'events': self.events(), 'trials': self.count_trials(),
                'account': self.get('account'), 'halt': self.get('halt'),
                'brief': self.get('brief'), 'heartbeat': self.get('heartbeat'),
                'orders': [dict(r) | {'payload': json.loads(r['payload'])} for r in
                           self.db.execute('SELECT * FROM orders ORDER BY time DESC LIMIT 100')]}

    @contextlib.contextmanager
    def lease(self):
        # One worker per state directory; released by OS on crashes.
        import fcntl
        path = Path(self.db.execute('PRAGMA database_list').fetchone()[2]).with_suffix('.lock')
        with path.open('w') as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeError('another desk process owns this state directory')
            yield
