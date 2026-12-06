import argparse
import datetime as dt
import json
import pathlib
import random
import threading
from .store import Store, utcnow
from .engine import Desk
from .data import write_bars
from .providers import Alpaca
from .strategies import DEFAULTS


def main():
    p=argparse.ArgumentParser(description='Fund Floor: research and paper trading only')
    p.add_argument('--mandate',default='mandate.json');p.add_argument('--state',default='state/desk.sqlite')
    p.add_argument('--data',default='data')
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('status');sub.add_parser('cycle');sub.add_parser('brief');sub.add_parser('research')
    sub.add_parser('risk');sub.add_parser('execute');sub.add_parser('reconcile')
    q=sub.add_parser('backtest');q.add_argument('symbol');q.add_argument('strategy',choices=DEFAULTS);q.add_argument('--params',type=json.loads)
    q=sub.add_parser('fetch');q.add_argument('symbol');q.add_argument('--start',default='2019-01-01T00:00:00Z')
    q=sub.add_parser('demo');q.add_argument('--symbol',default='DEMO')
    q=sub.add_parser('halt');q.add_argument('reason');q.add_argument('--flatten',action='store_true')
    q=sub.add_parser('resume');q.add_argument('--acknowledge',action='store_true',required=True)
    for name in ('run','serve'):
        q=sub.add_parser(name);q.add_argument('--host',default='127.0.0.1');q.add_argument('--port',type=int,default=3000)
    args=p.parse_args();config=json.loads(pathlib.Path(args.mandate).read_text());store=Store(args.state)
    desk=Desk(config,store,args.data)
    if args.command=='serve':
        from .web import server
        server(args.state,args.host,args.port).serve_forever();return
    if args.command=='run':
        from .web import server
        from .scheduler import run
        web=server(args.state,args.host,args.port);threading.Thread(target=web.serve_forever,daemon=True).start()
        try: run(desk,pathlib.Path(args.mandate))
        finally: web.shutdown()
        return
    # All mutations, including one-off commands, coordinate with the worker lease.
    if args.command=='status': result=store.snapshot()
    else:
        with store.lease():
            if args.command=='backtest':
                result=desk.test(args.symbol,args.strategy,args.params);desk.recheck()
                result=json.loads(store.db.execute('SELECT result FROM trials WHERE id=?',(result['trial_id'],)).fetchone()[0])
                result={k:v for k,v in result.items() if k!='oos_returns'}
            elif args.command=='fetch':
                bars=Alpaca().bars(args.symbol,args.start)
                path=pathlib.Path(args.data)/(args.symbol+'.csv')
                write_bars(path,bars,dict(source='Alpaca IEX',retrieved_at=utcnow(),point_in_time=False,
                                         includes_delisted=False,adjustment='all',synthetic=False,
                                         note='Current-symbol adjusted history; cannot establish PIT universe membership.'))
                result={'bars':len(bars),'path':str(path),'qualification':'unverified provenance; KILL until independently verified'}
            elif args.command=='demo':
                rng=random.Random(42);bars=[];date=dt.date(2019,1,1);price=100.
                while date<dt.date(2026,1,1):
                    if date.weekday()<5:
                        opening=price;price=max(1,price*(1+rng.gauss(.0003,.015)))
                        bars.append(dict(timestamp=date.isoformat()+'T21:00:00+00:00',open=opening,
                                         high=max(opening,price)*1.005,low=min(opening,price)*.995,close=price,volume=1000000))
                    date+=dt.timedelta(days=1)
                write_bars(pathlib.Path(args.data)/(args.symbol+'.csv'),bars,dict(source='deterministic synthetic fixture',
                           retrieved_at=utcnow(),point_in_time=False,includes_delisted=False,adjustment='none',synthetic=True))
                result={'status':'synthetic demo created; execution qualification blocked'}
            elif args.command=='cycle':
                desk.research();desk.quantify();desk.skepticism();desk.risk();result=desk.brief()
            elif args.command=='halt': desk.halt(args.reason,args.flatten);result=store.get('halt')
            elif args.command=='resume':
                if config['broker']=='alpaca_paper': desk.reconcile()
                account=store.get('account')
                if account['equity']<=account['peak']*(1-config['risk']['max_drawdown']):
                    raise ValueError('drawdown limit still breached; review mandate and capital before restart')
                if account['date']==utcnow()[:10] and account['equity']<=account['day_start']*(1-config['risk']['daily_stop']):
                    raise ValueError('daily stop still breached; wait until next session')
                store.put('halt',None);store.event('operator','resume',{'acknowledged':True});result={'status':'resumed'}
            else: result=getattr(desk,args.command)()
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=='__main__': main()
