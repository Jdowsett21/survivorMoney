import csv
import datetime as dt
import hashlib
import json
import math
from pathlib import Path


def load_bars(path):
    bars = []
    with Path(path).open() as f:
        for r in csv.DictReader(f):
            t = dt.datetime.fromisoformat(r['timestamp'].replace('Z', '+00:00'))
            if t.tzinfo is None:
                raise ValueError('bar timestamps must include a UTC offset')
            t = t.astimezone(dt.timezone.utc)
            b = {'timestamp': t.isoformat(), **{k: float(r[k]) for k in ('open','high','low','close','volume')}}
            if not all(math.isfinite(b[k]) for k in ('open','high','low','close','volume')):
                raise ValueError('non-finite bar')
            if min(b['open'], b['low'], b['close']) <= 0 or b['volume'] < 0:
                raise ValueError('invalid price or volume')
            if b['low'] > min(b['open'], b['close']) or b['high'] < max(b['open'], b['close']):
                raise ValueError('inconsistent OHLC')
            if bars and b['timestamp'] <= bars[-1]['timestamp']:
                raise ValueError('bars must be strictly ascending with no duplicates')
            bars.append(b)
    if len({b['timestamp'][:10] for b in bars}) != len(bars):
        raise ValueError('only one completed daily bar per UTC date is supported')
    if bars and dt.datetime.fromisoformat(bars[-1]['timestamp']) >= dt.datetime.now(dt.timezone.utc):
        raise ValueError('future or unclosed bar')
    return bars


def provenance(path):
    p = Path(path)
    meta = json.loads(p.with_suffix('.meta.json').read_text())
    digest = hashlib.sha256(p.read_bytes()).hexdigest()
    if meta.get('sha256') != digest:
        raise ValueError('data checksum differs from provenance manifest')
    required = ('source', 'retrieved_at', 'point_in_time', 'includes_delisted', 'adjustment')
    if any(k not in meta for k in required):
        raise ValueError('incomplete data provenance')
    if meta.get('synthetic'):
        raise ValueError('synthetic data cannot qualify for paper execution')
    return meta


def write_bars(path, bars, meta):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w') as f:
        w = csv.DictWriter(f, fieldnames=['timestamp','open','high','low','close','volume'])
        w.writeheader(); w.writerows(bars)
    meta['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix('.meta.json').write_text(json.dumps(meta, indent=2))
