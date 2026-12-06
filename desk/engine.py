import datetime as dt
import hashlib
import json
import math
from pathlib import Path
from . import backtest
from .data import load_bars, provenance
from .providers import Alpaca, scout_xai
from .store import utcnow
from .strategies import DEFAULTS, signal, atr, volatility, regime, size


def parse_time(value):
    # Python accepts normal RFC3339 timestamps, including subsecond quote times.
    return dt.datetime.fromisoformat(value.replace('Z','+00:00'))


class Desk:
    def __init__(self, config, store, data_dir):
        self.config=config; self.store=store; self.data_dir=Path(data_dir)
        if config['broker'] not in ('local','alpaca_paper'):
            raise ValueError('only local or alpaca_paper brokers are implemented')
        self.validate_config()
        if not store.get('account'):
            store.put('account',dict(cash=config['capital'],equity=config['capital'],peak=config['capital'],
                                    day_start=config['capital'],date=utcnow()[:10],positions={},paper_start=None))

    def validate_config(self):
        c=self.config; r=c['risk']
        if not 0<r['per_trade']<=.01 or not 0<r['daily_stop']<=.03 or not 0<r['max_drawdown']<=.10:
            raise ValueError('risk exceeds blueprint hard limits')
        if not 0<r['max_weight']<=1 or not 0<r['target_vol']<=1 or not 1<=r['max_positions']<=5:
            raise ValueError('invalid exposure limits')
        if not 0<r['max_slippage']<=.005 or not 0<r['max_quote_age_seconds']<=300:
            raise ValueError('invalid quote / slippage limits')
        if not all(isinstance(v,(int,float)) and math.isfinite(v) and v>=0 for v in c['costs'].values()):
            raise ValueError('invalid costs')
        g=c['gates']
        if g['oos_sharpe']<1 or g['deflated_sharpe']<.95 or g['t_stat']<3 or g['max_drawdown']>.20 or g['min_trades']<100 or g['min_years']<5:
            raise ValueError('statistical gates cannot be weaker than the blueprint')
        if c['capital']<=0 or c['max_ideas']>10 or c['max_ideas']<1:
            raise ValueError('invalid capital or research cap')
        if c['walk_forward']['window_bars']<300 or c['walk_forward']['train_fraction']!=.70:
            raise ValueError('walk-forward requires a 70/30 split and adequate history')

    def research(self):
        news=[]
        try: news=Alpaca().news(self.config['watchlist'])
        except ValueError: pass
        self.store.event('scout','sources',{'news':news,'xai':scout_xai(self.config['markets'])})
        cards=[]
        for symbol in self.config['watchlist']:
            for name in DEFAULTS:
                if len(cards)>=self.config['max_ideas']: break
                cards.append(dict(symbol=symbol,strategy=name,params=DEFAULTS[name],owner='analyst',
                                  status='needs_data',evidence='Price-based baseline; no return claim',
                                  next_step='verify data and register a fixed-parameter experiment'))
        self.store.put('cards',cards); self.store.event('analyst','hypothesis_cards',cards)
        return cards

    def test(self, symbol, name, params=None):
        params=params or DEFAULTS[name]
        trial_id=self.store.trial(symbol,name,params)
        try:
            path=self.data_dir/(symbol+'.csv'); bars=load_bars(path); meta=provenance(path)
            # Include every earlier attempt (including crashes). Daily Sharpe units.
            sharpes=[]
            for r in self.store.db.execute('SELECT result FROM trials ORDER BY id'):
                result=json.loads(r[0]) if r[0] else {}
                sharpes.append(result.get('oos_sharpe',0)/math.sqrt(252))
            result=backtest.evaluate(bars,name,params,self.config,sharpes,meta)
            result.update(symbol=symbol,strategy=name,trial_id=trial_id,data_sha256=meta['sha256'],
                          tested_at=utcnow(),trial_count=self.store.count_trials())
        except (OSError,ValueError,KeyError) as e:
            result=dict(verdict='KILL',failures=[str(e)],symbol=symbol,strategy=name,trial_id=trial_id)
        self.store.finish_trial(trial_id,result)
        self.store.event('skeptic','verdict',{k:v for k,v in result.items() if k!='oos_returns'})
        return result

    def quantify(self):
        # No generated Python is executed; Quant compiles cards into approved templates.
        cards=self.store.get('cards',[])
        self.store.event('quant','registered_templates',cards)
        return cards

    def skepticism(self):
        for card in self.store.get('cards',[]):
            self.test(card['symbol'],card['strategy'],card['params'])
        # A later experiment increases the multiple-testing penalty for earlier winners.
        self.recheck()

    def recheck(self):
        rows=list(self.store.db.execute('SELECT id,result FROM trials ORDER BY id'))
        results=[json.loads(r['result']) if r['result'] else {} for r in rows]
        sharpes=[r.get('oos_sharpe',0)/math.sqrt(252) for r in results]
        survivors=[]
        for row,result in zip(rows,results):
            if 'oos_returns' not in result: continue
            result.update(backtest.metrics(result['oos_returns'],sharpes))
            # Preserve every failure except the DSR gate, which is recalculated.
            failures=[f for f in result['failures'] if f!='deflated_sharpe']
            if result['deflated_sharpe']<self.config['gates']['deflated_sharpe']: failures.append('deflated_sharpe')
            result.update(failures=failures,verdict='KILL' if failures else 'PASS',trial_count=len(rows))
            self.store.finish_trial(row['id'],result)
            if result['verdict']=='PASS': survivors.append(result)
        # Most recent passing experiment per symbol; no overlapping duplicate exposure.
        self.store.put('survivors',list({r['symbol']:r for r in survivors}.values()))

    def risk(self):
        self.recheck(); plans=[]
        for r in self.store.get('survivors',[]):
            path=self.data_dir/(r['symbol']+'.csv'); meta=provenance(path)
            if meta['sha256']!=r['data_sha256']: continue
            bars=load_bars(path)
            if (dt.datetime.now(dt.timezone.utc)-parse_time(bars[-1]['timestamp'])).total_seconds()>4*86400:
                continue
            if not signal(r['strategy'],bars,r['params']): continue
            price=bars[-1]['close']; stop=price-r['params']['stop_atr']*atr(bars)
            state,mult=regime(bars); account=self.store.get('account')
            qty=size(account['equity'],price,stop,volatility(bars),self.config['risk'],mult)
            if qty<1: continue
            plans.append(dict(symbol=r['symbol'],strategy=r['strategy'],trial_id=r['trial_id'],
                              entry=round(price,2),stop=round(stop,2),target=round(price+2*(price-stop),2),
                              qty=qty,regime=state,asof=utcnow(),data_sha256=meta['sha256']))
        self.store.put('plans',plans); self.store.event('risk','plans',plans)
        return plans

    def halt(self, reason, flatten=False):
        self.store.put('halt',{'reason':reason,'time':utcnow(),'flatten_requested':flatten})
        self.store.event('risk','kill_switch',{'reason':reason})
        if flatten:
            if self.config['broker']=='alpaca_paper':
                try:
                    result=Alpaca().flatten(); self.store.event('risk','flatten_requested',result)
                except Exception as e:
                    self.store.event('risk','flatten_failed',{'error':type(e).__name__,'action':'manual broker intervention required'})
                    raise
            else:
                a=self.store.get('account'); a['positions']={}; a['cash']=a['equity']; self.store.put('account',a)
                self.store.event('risk','simulation_flatten',{'equity':a['equity'],'note':'Uses last marked prices; not a real fill'})

    def mark(self, quotes):
        a=self.store.get('account'); today=utcnow()[:10]
        # Overnight gap losses belong to the new day, relative to the prior close.
        if a['date']!=today: a.update(date=today,day_start=a['equity'])
        for sym,p in list(a['positions'].items()):
            q=quotes.get(sym)
            if not q: raise ValueError('missing mark for '+sym)
            self.check_quote(q)
            p['mark']=q['price']
            if q['price']<=p['stop'] or q['price']>=p['target']:
                fee=sum(self.config['costs'].values())/10000
                proceeds=p['qty']*q['price']*(1-fee); a['cash']+=proceeds
                pnl=proceeds-p['cost']
                self.store.event('risk','simulated_exit',dict(symbol=sym,price=q['price'],pnl=pnl))
                del a['positions'][sym]
        a['equity']=a['cash']+sum(p['qty']*p['mark'] for p in a['positions'].values())
        a['peak']=max(a['peak'],a['equity']); self.store.put('account',a)
        if a['equity']<=a['day_start']*(1-self.config['risk']['daily_stop']): self.halt('daily loss limit',True)
        elif a['equity']<=a['peak']*(1-self.config['risk']['max_drawdown']): self.halt('drawdown limit',True)
        return a

    def check_quote(self,q):
        age=(dt.datetime.now(dt.timezone.utc)-parse_time(q['timestamp'])).total_seconds()
        if not math.isfinite(q['price']) or q['price']<=0 or age<0 or age>self.config['risk']['max_quote_age_seconds']:
            raise ValueError('invalid or stale quote')
        if not q.get('source'): raise ValueError('quote source required')

    def execute(self, quote_provider=None):
        if not self.config['paper_enabled'] or self.store.get('halt'):
            return {'status':'paused','reason':'paper start disabled or desk halted'}
        self.risk()  # Revalidate provenance and all statistical gates immediately before orders.
        broker=Alpaca() if self.config['broker']=='alpaca_paper' else None
        if quote_provider is None:
            quote_provider=(broker or Alpaca()).quote
        if broker:
            self.reconcile()
            if self.store.get('halt'): return {'status':'halted'}
            if not broker.trade('/v2/clock')['is_open']: return {'status':'market_closed'}
        elif not self.market_open():
            return {'status':'market_closed'}
        for p in self.store.get('plans',[]):
            a=self.store.get('account')
            if p['symbol'] in a['positions']: continue
            if len(a['positions'])>=self.config['risk']['max_positions']: break
            q=quote_provider(p['symbol']); self.check_quote(q)
            if abs(q['price']/p['entry']-1)>self.config['risk']['max_slippage']:
                self.store.event('risk','do_not_chase',p); continue
            if not p['stop']<q['price']<p['target']: continue
            # Recheck risk at quote price and reduce size; never increase the signed plan.
            qty=min(p['qty'],math.floor(a['equity']*self.config['risk']['per_trade']/(q['price']-p['stop'])))
            fee=sum(self.config['costs'].values())/10000
            qty=min(qty,math.floor(a['cash']/(p['entry']*(1+fee))))
            if qty<1: continue
            p=dict(p,qty=qty)
            order_id='desk-'+hashlib.sha256((str(p['trial_id'])+p['symbol']+utcnow()[:10]).encode()).hexdigest()[:32]
            if self.store.db.execute('SELECT 1 FROM orders WHERE id=?',(order_id,)).fetchone(): continue
            self.store.db.execute('INSERT INTO orders VALUES(?,?,?,?)',(order_id,utcnow(),'pending',json.dumps(p)))
            self.store.db.commit() # Persist intent before network call; never blind-retry ambiguous submissions.
            if broker:
                response=broker.submit(order_id,p)
                self.store.event('risk','paper_submitted',{'id':order_id,'response':response})
                status='submitted'
            else:
                price=q['price']
                # A buy limit cannot simulate a fill ABOVE its limit.
                if price>p['entry']:
                    self.store.db.execute('UPDATE orders SET status=? WHERE id=?',('unfilled',order_id));self.store.db.commit();continue
                cost=qty*price*(1+fee);a['cash']-=cost
                a['positions'][p['symbol']]=dict(qty=qty,mark=price,stop=p['stop'],target=p['target'],cost=cost)
                a['equity']=a['cash']+sum(x['qty']*x['mark'] for x in a['positions'].values())
                if not a['paper_start']: a['paper_start']=utcnow()
                self.store.put('account',a); status='simulated_fill'
                self.store.event('risk',status,dict(p,price=price,source=q['source']))
            self.store.db.execute('UPDATE orders SET status=? WHERE id=?',(status,order_id));self.store.db.commit()
            if broker:
                # Include newly accepted open orders in capacity before considering another plan.
                self.reconcile()
        return {'status':'paper_cycle_complete'}

    def reconcile(self):
        if self.config['broker']!='alpaca_paper': return
        broker=Alpaca(); remote=broker.trade('/v2/account'); positions=broker.trade('/v2/positions')
        open_orders=broker.trade('/v2/orders?status=open&nested=true&limit=500')
        a=self.store.get('account'); today=utcnow()[:10]; equity=float(remote['equity'])
        if a.get('broker')!='alpaca_paper':
            if positions or open_orders or abs(equity/self.config['capital']-1)>.01:
                self.halt('use an empty dedicated paper account funded to mandate capital')
                raise ValueError('paper account allocation mismatch')
            a.update(peak=equity,day_start=float(remote['last_equity']),broker='alpaca_paper')
        if a['date']!=today: a.update(date=today,day_start=float(remote['last_equity']))
        a.update(cash=max(0,min(float(remote['cash']),float(remote['buying_power']))),equity=equity,peak=max(a['peak'],equity),
                 positions={p['symbol']:{'qty':float(p['qty']),'mark':float(p['current_price'])} for p in positions})
        # Reserve capacity / cash for outstanding entry orders; bracket exits don't reserve entries.
        for o in open_orders:
            if o['side']=='buy':
                a['positions'].setdefault(o['symbol'],{'pending':True})
                a['cash']=max(0,a['cash']-float(o['qty'])*float(o.get('limit_price') or 0))
        self.store.put('account',a)
        for row in list(self.store.db.execute("SELECT id,payload FROM orders WHERE status IN ('pending','submitted','partially_filled')")):
            try: order=broker.find_order(row['id'])
            except Exception:
                self.halt('ambiguous order: reconcile manually before resuming'); raise
            self.store.db.execute('UPDATE orders SET status=? WHERE id=?',(order['status'],row['id']));self.store.db.commit()
            plan=json.loads(row['payload'])
            if order.get('filled_avg_price'):
                if not a['paper_start']: a['paper_start']=utcnow();self.store.put('account',a)
                if abs(float(order['filled_avg_price'])/plan['entry']-1)>self.config['risk']['max_slippage']:
                    self.halt('paper fill slippage limit',True);return
        if equity<=a['day_start']*(1-self.config['risk']['daily_stop']): self.halt('daily loss limit',True)
        elif equity<=a['peak']*(1-self.config['risk']['max_drawdown']): self.halt('drawdown limit',True)

    @staticmethod
    def market_open():
        # Local fallback is conservative but not a holiday calendar. Alpaca mode uses broker clock.
        from zoneinfo import ZoneInfo
        t=dt.datetime.now(ZoneInfo('America/New_York'))
        return t.weekday()<5 and (9,35)<=(t.hour,t.minute)<(16,0)

    def monitor(self):
        if not self.config['paper_enabled']: return
        if self.config['broker']=='alpaca_paper':
            self.reconcile()
            if self.market_open():
                try:
                    for symbol in self.store.get('account')['positions']:
                        self.check_quote(Alpaca().quote(symbol))
                except (ValueError,OSError):
                    self.halt('paper quote monitoring unavailable',True);raise
            return
        a=self.store.get('account')
        if not a['positions'] or not self.market_open(): return
        provider=Alpaca()
        try: self.mark({s:provider.quote(s) for s in a['positions']})
        except (ValueError,OSError): self.halt('price monitoring unavailable',True);raise

    def brief(self):
        self.recheck()
        a=self.store.get('account'); age=0
        if a['paper_start']: age=(dt.datetime.now(dt.timezone.utc)-parse_time(a['paper_start'])).days
        report=dict(time=utcnow(),ideas_tested=self.store.count_trials(),survivors=[
            {k:v for k,v in r.items() if k not in ('oos_returns',)} for r in self.store.get('survivors',[])],
            account=a,halt=self.store.get('halt'),paper_days=age,live_enabled=False,
            needs_you=['configure data provenance and paper credentials'] if not self.store.get('survivors') else ['review paper start'],
            promotion='Unavailable: live execution is deliberately unimplemented. Thirty days and independent comparison required.')
        self.store.put('brief',report);self.store.event('chief-of-staff','brief',report)
        return report
