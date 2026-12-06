import datetime as dt
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .store import Store

HTML = '''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fund Floor · Paper Research Desk</title><style>
body{background:#0c1421;color:#dbe7f5;font:16px system-ui;margin:0;padding:32px;max-width:1200px}h1{font-size:34px;margin-bottom:4px}small{color:#9caec4}.grid{display:flex;gap:16px;flex-wrap:wrap;margin:24px 0}.card{background:#162338;padding:24px;border:1px solid #293d58;border-radius:14px;min-width:180px}.value{font-size:30px;color:#9de1c1}pre{white-space:pre-wrap;word-break:break-word;font:13px ui-monospace;background:#162338;padding:20px;border-radius:12px}button{padding:10px;border-radius:8px;background:#9de1c1;border:0;cursor:pointer}.pill{color:#9de1c1}</style></head><body>
<small>FUND FLOOR / RESEARCH OPERATIONS</small><h1>One desk. Six roles. Evidence first.</h1>
<p class="pill">PAPER ONLY · Live execution unavailable</p><p>Chief of Staff → Scout → Analyst → Quant → Skeptic → Risk</p>
<div class="grid"><div class="card">Experiments<div class="value" id="trials">—</div></div><div class="card">Equity<div class="value" id="equity">—</div></div><div class="card">Worker<div class="value" id="worker">—</div></div></div>
<button onclick="refresh()">Refresh journal</button><h2>Desk state</h2><pre id="state"></pre><h2>Morning brief</h2><pre id="brief"></pre><h2>Decision journal</h2><pre id="events"></pre>
<script>async function refresh(){try{const r=await fetch('/api/status');const d=await r.json();document.getElementById('trials').textContent=d.trials;document.getElementById('equity').textContent=d.account?new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(d.account.equity):'Not initialized';document.getElementById('worker').textContent=d.worker_health;for(const k of ['brief','events'])document.getElementById(k).textContent=JSON.stringify(d[k],null,2);document.getElementById('state').textContent=JSON.stringify({halt:d.halt,heartbeat:d.heartbeat,orders:d.orders},null,2)}catch(e){document.getElementById('worker').textContent='Disconnected'}}refresh();setInterval(refresh,30000)</script></body></html>'''


def server(path, host='127.0.0.1', port=3000):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path not in ('/','/healthz','/api/status'):
                self.send_error(404);return
            if self.path=='/': body=HTML.encode();kind='text/html';code=200
            else:
                store=Store(path)
                try: d=store.snapshot()
                finally: store.db.close()
                h=d['heartbeat'];fresh=h and h['status']=='running' and (dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(h['time'])).total_seconds()<120
                d['worker_health']='running' if fresh else 'stopped or stale'
                code=200 if self.path=='/api/status' or fresh else 503
                body=json.dumps(d if self.path=='/api/status' else {'worker':d['worker_health']}).encode();kind='application/json'
            self.send_response(code);self.send_header('Content-Type',kind+'; charset=utf-8');self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(body)
        def log_message(self,*args): pass
    return ThreadingHTTPServer((host,port),Handler)
