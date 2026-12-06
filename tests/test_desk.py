import copy
import datetime as dt
import json
import math
import pathlib
import random
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo
from desk.backtest import evaluate, metrics, simulate
from desk.data import load_bars, write_bars, provenance
from desk.engine import Desk
from desk.scheduler import tick
from desk.store import Store, utcnow
from desk.strategies import DEFAULTS, signal, size

ROOT=pathlib.Path(__file__).resolve().parents[1]


def history(n=1900):
    rng=random.Random(12);result=[];price=100.;day=dt.date(2019,1,1)
    while len(result)<n:
        if day.weekday()<5:
            opening=price;price=max(1,price*(1+rng.gauss(.0005,.01)))
            result.append(dict(timestamp=day.isoformat()+'T21:00:00+00:00',open=opening,
                               high=max(opening,price)*1.01,low=min(opening,price)*.99,close=price,volume=10000))
        day+=dt.timedelta(days=1)
    return result


class DeskTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=pathlib.Path(self.tmp.name);self.config=json.loads((ROOT/'mandate.json').read_text())
        self.store=Store(self.path/'test.sqlite');self.addCleanup(self.store.db.close)
        self.desk=Desk(self.config,self.store,self.path)

    def test_trials_record_missing_data(self):
        result=self.desk.test('MISSING','momentum')
        self.assertEqual(result['verdict'],'KILL');self.assertEqual(self.store.count_trials(),1)
        self.assertIsNotNone(self.store.db.execute('SELECT result FROM trials').fetchone()[0])

    def test_checksum_and_synthetic_block(self):
        path=self.path/'DEMO.csv'
        write_bars(path,history(10),dict(source='fixture',retrieved_at=utcnow(),point_in_time=True,
                                        includes_delisted=True,adjustment='none',synthetic=True))
        with self.assertRaisesRegex(ValueError,'synthetic'): provenance(path)
        meta=json.loads(path.with_suffix('.meta.json').read_text());meta['synthetic']=False
        path.with_suffix('.meta.json').write_text(json.dumps(meta));self.assertTrue(provenance(path))
        path.write_text(path.read_text()+'\n')
        with self.assertRaisesRegex(ValueError,'checksum'): provenance(path)

    def test_walk_forward_unseen_nonoverlapping(self):
        bars=history();r=evaluate(bars,'momentum',DEFAULTS['momentum'],self.config,[0.],
                                  {'point_in_time':True,'includes_delisted':True})
        self.assertGreater(len(r['folds']),2)
        for a,b in zip(r['folds'],r['folds'][1:]): self.assertLess(a['test_end'],b['test_start'])
        self.assertEqual(sum(f['test_bars'] for f in r['folds']),len(r['oos_returns']))
        self.assertTrue(0<=r['deflated_sharpe']<=1)

    def test_failed_provenance_and_gate_enforced(self):
        r=evaluate(history(),'momentum',DEFAULTS['momentum'],self.config,[0.],{})
        self.assertEqual(r['verdict'],'KILL')
        self.assertIn('point-in-time / delisted-universe provenance unverified',r['failures'])

    def test_selection_penalty_grows(self):
        rng=random.Random(8);returns=[rng.gauss(.001,.01) for _ in range(400)]
        self.assertGreater(metrics(returns,[0.])['deflated_sharpe'],metrics(returns,[0.]*100)['deflated_sharpe'])

    def test_future_bar_is_not_visible_to_signal(self):
        bars=history(800);seen=[]
        def spy(name, supplied, params):
            seen.append(supplied[-1]['timestamp']);return 0
        with patch('desk.backtest.signal',side_effect=spy):
            simulate(bars,'momentum',DEFAULTS['momentum'],530,540,self.config)
        self.assertEqual(seen,[bars[i-1]['timestamp'] for i in range(530,539)])

    def test_costs_reduce_flat_market_pnl(self):
        bars=history(600)
        for b in bars: b.update(open=100.,close=100.,high=101.,low=99.)
        with patch('desk.backtest.signal',return_value=1),patch('desk.backtest.volatility',return_value=.2),patch('desk.backtest.regime',return_value=('CALM',1.)):
            returns,trades=simulate(bars,'momentum',DEFAULTS['momentum'],530,540,self.config)
        self.assertLess(sum(trades),0);self.assertLess(math.prod(1+r for r in returns),1)

    def test_risk_sizing_never_leverages(self):
        qty=size(10000,100,98,.2,self.config['risk'])
        self.assertLessEqual(qty*100,2000);self.assertLessEqual(qty*2,100)
        self.assertEqual(size(10000,100,101,.2,self.config['risk']),0)

    def test_limits_reject_unsafe_config(self):
        c=copy.deepcopy(self.config);c['risk']['daily_stop']=.50
        with self.assertRaises(ValueError): Desk(c,self.store,self.path)
        c=copy.deepcopy(self.config);c['broker']='live'
        with self.assertRaises(ValueError): Desk(c,self.store,self.path)

    def test_stale_quote_rejected(self):
        with self.assertRaisesRegex(ValueError,'stale'):
            self.desk.check_quote({'price':100.,'timestamp':'2020-01-01T00:00:00Z','source':'fixture'})

    def test_daily_stop_flattens_simulation(self):
        a=self.store.get('account');a.update(cash=0,equity=10000,peak=10000,day_start=10000,
            positions={'SPY':dict(qty=100,mark=100,stop=80,target=120,cost=10000)})
        self.store.put('account',a)
        self.desk.mark({'SPY':dict(price=96.,timestamp=utcnow(),source='test')})
        self.assertEqual(self.store.get('halt')['reason'],'daily loss limit')
        self.assertEqual(self.store.get('account')['positions'],{})
        self.assertEqual(self.store.get('account')['cash'],9600)

    def test_paused_execution_cannot_request_quotes(self):
        result=self.desk.execute(lambda s:self.fail('quote requested while paused'))
        self.assertEqual(result['status'],'paused')

    def test_duplicate_order_avoided_and_cash_reserved(self):
        self.config['paper_enabled']=True
        plan=dict(symbol='SPY',trial_id=1,qty=10,entry=100.,stop=98.,target=104.)
        def risk(): self.store.put('plans',[plan])
        with patch.object(self.desk,'risk',side_effect=risk),patch.object(self.desk,'market_open',return_value=True):
            for _ in range(2):self.desk.execute(lambda s:dict(price=100.,timestamp=utcnow(),source='fixture'))
        a=self.store.get('account')
        self.assertAlmostEqual(a['cash'],8999.);self.assertEqual(a['positions']['SPY']['qty'],10)
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM orders').fetchone()[0],1)

    def test_simulated_limit_does_not_fill_above_limit(self):
        self.config['paper_enabled']=True
        plan=dict(symbol='SPY',trial_id=1,qty=10,entry=100.,stop=98.,target=104.)
        with patch.object(self.desk,'risk',side_effect=lambda:self.store.put('plans',[plan])),patch.object(self.desk,'market_open',return_value=True):
            self.desk.execute(lambda s:dict(price=100.1,timestamp=utcnow(),source='fixture'))
        self.assertEqual(self.store.get('account')['positions'],{})

    def test_scheduler_runs_once_and_does_not_catch_up_orders(self):
        when=dt.datetime(2026,12,4,14,0,tzinfo=ZoneInfo('America/New_York'))
        with patch.object(self.desk,'execute',side_effect=AssertionError('late order')):
            tick(self.desk,when);count=self.store.db.execute('SELECT count(*) FROM jobs').fetchone()[0]
            tick(self.desk,when)
        self.assertEqual(count,self.store.db.execute('SELECT count(*) FROM jobs').fetchone()[0])
        self.assertTrue(any(e['kind']=='execution_skipped' for e in self.store.events()))

    def test_lease_blocks_second_writer(self):
        other=Store(self.path/'test.sqlite');self.addCleanup(other.db.close)
        with self.store.lease():
            with self.assertRaises(RuntimeError):
                with other.lease(): pass

    def test_paper_broker_is_not_configurable_to_live(self):
        from desk.providers import Alpaca
        self.assertEqual(Alpaca.trade_host,'https://paper-api.alpaca.markets')

    def test_broker_allocation_mismatch_halts(self):
        from unittest.mock import MagicMock
        self.config['broker']='alpaca_paper'
        provider=MagicMock()
        provider.trade.side_effect=[{'equity':'100000','last_equity':'100000','cash':'100000','buying_power':'200000'},[],[]]
        with patch('desk.engine.Alpaca',return_value=provider):
            with self.assertRaisesRegex(ValueError,'allocation mismatch'): self.desk.reconcile()
        self.assertIsNotNone(self.store.get('halt'))

    def test_ambiguous_submission_persisted_before_network(self):
        from unittest.mock import MagicMock
        self.config.update(broker='alpaca_paper',paper_enabled=True)
        plan=dict(symbol='SPY',trial_id=1,qty=10,entry=100.,stop=98.,target=104.)
        provider=MagicMock();provider.trade.return_value={'is_open':True}
        provider.submit.side_effect=OSError('network interrupted')
        with patch('desk.engine.Alpaca',return_value=provider),patch.object(self.desk,'reconcile'),patch.object(self.desk,'risk',side_effect=lambda:self.store.put('plans',[plan])):
            with self.assertRaises(OSError):
                self.desk.execute(lambda s:dict(price=100.,timestamp=utcnow(),source='fixture'))
            self.desk.execute(lambda s:dict(price=100.,timestamp=utcnow(),source='fixture'))
        self.assertEqual(provider.submit.call_count,1)
        self.assertEqual(self.store.db.execute('SELECT status FROM orders').fetchone()[0],'pending')

    def test_broker_bracket_contains_protective_stop(self):
        from desk.providers import Alpaca
        with patch.dict('os.environ',{'ALPACA_API_KEY':'fixture','ALPACA_SECRET_KEY':'fixture'}):
            broker=Alpaca()
        with patch.object(broker,'trade',return_value={}) as submit:
            broker.submit('test-id',dict(symbol='SPY',qty=10,entry=100.,stop=98.,target=104.))
        body=submit.call_args.args[2]
        self.assertEqual(body['order_class'],'bracket')
        self.assertEqual(body['type'],'limit')
        self.assertEqual(body['stop_loss']['stop_price'],'98.0')

    def test_bar_validation(self):
        path=self.path/'BAD.csv'
        write_bars(path,history(3),{})
        self.assertEqual(len(load_bars(path)),3)
        text=path.read_text();path.write_text(text+text.splitlines()[1]+'\n')
        with self.assertRaises(ValueError):load_bars(path)


if __name__=='__main__': unittest.main()
