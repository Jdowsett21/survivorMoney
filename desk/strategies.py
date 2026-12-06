import math
import statistics


DEFAULTS = {
    'momentum': {'lookback': 126, 'trend': 200, 'stop_atr': 2.0},
    'breakout': {'lookback': 20, 'trend': 50, 'stop_atr': 2.0},
    'mean_reversion': {'lookback': 20, 'z': 2.0, 'stop_atr': 2.0}
}


def validate(name, params):
    if name not in DEFAULTS or set(params) != set(DEFAULTS[name]) or len(params) > 3:
        raise ValueError('unknown strategy or invalid parameter set')
    for key, value in params.items():
        if not isinstance(value, (float, int)) or not math.isfinite(value) or value <= 0:
            raise ValueError('parameters must be positive finite numbers')
        if key in ('lookback', 'trend') and (int(value) != value or value < 2 or value > 504):
            raise ValueError('lookbacks must be integers between 2 and 504')


def signal(name, bars, params):
    """Only supplied completed bars are visible; caller fills at the NEXT open."""
    validate(name, params)
    n = int(params['lookback'])
    if len(bars) < max(22, n+1, int(params.get('trend', 2))):
        return 0
    closes = [b['close'] for b in bars]
    if name == 'momentum':
        return int(closes[-1] > closes[-1-n] and closes[-1] > statistics.mean(closes[-int(params['trend']):]))
    if name == 'breakout':
        return int(closes[-1] > max(b['high'] for b in bars[-n-1:-1]) and
                   closes[-1] > statistics.mean(closes[-int(params['trend']):]))
    std = statistics.pstdev(closes[-n:])
    return int(std > 0 and (closes[-1]-statistics.mean(closes[-n:]))/std < -params['z'])


def volatility(bars):
    closes = [b['close'] for b in bars[-21:]]
    if len(closes) < 21:
        raise ValueError('20 returns required for volatility')
    return statistics.stdev([math.log(b/a) for a,b in zip(closes, closes[1:])]) * math.sqrt(252)


def atr(bars):
    return statistics.mean(max(b['high']-b['low'], abs(b['high']-a['close']), abs(b['low']-a['close']))
                           for a,b in zip(bars[-15:-1], bars[-14:]))


def regime(bars):
    vol = volatility(bars)
    closes = [b['close'] for b in bars]
    if vol > .60 or closes[-1]/closes[-6]-1 < -.10:
        return 'FREE_FALL', 0.0
    if vol > .30:
        return 'NERVOUS', .4
    if closes[-1] < statistics.mean(closes[-min(200,len(closes)):]):
        return 'RANGING', .7
    return 'CALM', 1.0


def size(equity, price, stop, vol, risk, multiplier=1.0):
    if not all(math.isfinite(v) and v > 0 for v in (equity, price, vol)) or not 0 < stop < price:
        return 0
    weight = min(risk['target_vol']/vol, risk['max_weight']) * multiplier
    return max(0, math.floor(min(equity*weight/price, equity*risk['per_trade']/(price-stop))))
