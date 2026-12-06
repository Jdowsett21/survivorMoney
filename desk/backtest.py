"""Fixed-parameter 70/30 rolling windows; OOS bars appear at most once."""
import datetime as dt
import math
import statistics as st
from statistics import NormalDist
from .strategies import signal, atr, volatility, regime, size, validate


def metrics(returns, trial_sharpes):
    n = len(returns)
    if n < 3 or st.stdev(returns) == 0:
        return dict(oos_sharpe=0.0, deflated_sharpe=0.0, t_stat=0.0)
    mean, sd = st.mean(returns), st.stdev(returns)
    sr = mean/sd  # Daily Sharpe; DSR inputs must have the same units.
    skew = st.mean(((r-mean)/sd)**3 for r in returns)
    kurt = st.mean(((r-mean)/sd)**4 for r in returns)
    trials = len(trial_sharpes)
    # Expected maximum Sharpe under multiple selection; cross-trial dispersion.
    sigma = st.stdev(trial_sharpes) if trials > 1 else 0.0
    # Insufficient variation must not imply no multiple-testing penalty.
    sigma = max(sigma, 1/math.sqrt(n-1))
    benchmark = 0.0
    if trials > 1:
        norm = NormalDist(); gamma = .5772156649015329
        benchmark = sigma*((1-gamma)*norm.inv_cdf(1-1/trials)+gamma*norm.inv_cdf(1-1/(trials*math.e)))
    denominator = 1-skew*sr+(kurt-1)*sr*sr/4
    dsr = NormalDist().cdf((sr-benchmark)*math.sqrt(n-1)/math.sqrt(max(denominator, 1e-12)))
    return dict(oos_sharpe=sr*math.sqrt(252), deflated_sharpe=dsr, t_stat=sr*math.sqrt(n))


def simulate(bars, name, params, start, end, config):
    cash = config['capital']; pos = None; equity = cash; returns = []; trades = []
    rate = sum(config['costs'].values())/10000
    for i in range(start, end):
        b = bars[i]; history = bars[:i]; old = equity
        if pos:
            # Gaps through stops fill at the open. Intrabar stop wins ambiguity.
            if b['open'] <= pos['stop']:
                exit_price = b['open']
            elif i == end-1 or not signal(name, history, params):
                exit_price = b['open']
            elif b['open'] >= pos['target']:
                exit_price = b['open']
            elif b['low'] <= pos['stop']:
                exit_price = pos['stop']
            elif b['high'] >= pos['target']:
                exit_price = pos['target']
            else:
                exit_price = None
            if exit_price is not None:
                proceeds = pos['qty']*exit_price*(1-rate)
                cash += proceeds
                trades.append(proceeds-pos['cost']); pos = None
        elif i < end-1 and signal(name, history, params):
            stop = b['open']-atr(history)*params['stop_atr']
            _, mult = regime(history)
            qty = size(cash,b['open'],stop,volatility(history),config['risk'],mult)
            qty = min(qty, math.floor(cash/(b['open']*(1+rate))))
            if qty:
                cost = qty*b['open']*(1+rate); cash -= cost
                pos = dict(qty=qty, stop=stop, target=b['open']+2*(b['open']-stop), cost=cost)
                if b['low'] <= stop:
                    proceeds = qty*stop*(1-rate); cash += proceeds
                    trades.append(proceeds-cost); pos = None
                elif b['high'] >= pos['target']:
                    proceeds = qty*pos['target']*(1-rate);cash += proceeds
                    trades.append(proceeds-cost);pos = None
        equity = cash+(pos['qty']*b['close'] if pos else 0)
        returns.append(equity/old-1)
    return returns, trades


def evaluate(bars, name, params, config, trial_sharpes, metadata):
    validate(name, params)
    gates = config['gates']; failures = []
    if len(bars) < 2:
        return {'verdict':'KILL','failures':['insufficient history']}
    span = (dt.datetime.fromisoformat(bars[-1]['timestamp'])-dt.datetime.fromisoformat(bars[0]['timestamp'])).days/365.25
    years = {int(b['timestamp'][:4]) for b in bars}
    if span < gates['min_years'] or len(bars) < gates['min_years']*240:
        failures.append('five years of daily history required')
    if not set(gates['required_years']).issubset(years):
        failures.append('required crash/bear years missing')
    if not metadata.get('point_in_time') or not metadata.get('includes_delisted'):
        failures.append('point-in-time / delisted-universe provenance unverified')
    window = config['walk_forward']['window_bars']; train = int(window*config['walk_forward']['train_fraction'])
    test = window-train; returns=[]; trades=[]; folds=[]
    for start in range(0, max(0,len(bars)-train), test):
        a=start+train; b=min(start+window,len(bars))
        if b-a < 20: break
        r,t = simulate(bars,name,params,a,b,config); returns.extend(r); trades.extend(t)
        folds.append({'train_start':bars[start]['timestamp'],'test_start':bars[a]['timestamp'],
                      'test_end':bars[b-1]['timestamp'],'test_bars':b-a})
    if not returns:
        return {'verdict':'KILL','failures':failures+['no walk-forward windows'],'folds':[]}
    # Actual OOS equity curve including mark-to-market loss, not just closed trades.
    level=peak=1.; max_dd=0.
    for r in returns:
        level*=1+r; peak=max(peak,level); max_dd=max(max_dd,1-level/peak)
    result = metrics(returns, trial_sharpes)
    result.update(max_drawdown=max_dd, trades=len(trades), total_return=level-1,
                  win_rate=sum(t>0 for t in trades)/max(1,len(trades)), folds=folds,
                  history_years=span, oos_returns=returns, params=params)
    for key in ('oos_sharpe','deflated_sharpe','t_stat'):
        if result[key] < gates[key]: failures.append(key)
    if max_dd > gates['max_drawdown']: failures.append('max_drawdown')
    if len(trades) < gates['min_trades']: failures.append('min_trades')
    result.update(verdict='KILL' if failures else 'PASS', failures=failures)
    return result
