import datetime as dt
import hashlib
import json
import signal
import time
from zoneinfo import ZoneInfo
from .store import utcnow

# Market/session dates, DST and job identities are evaluated in New York time.
SCHEDULE = [('22:00','plan'),('22:10','research'),('00:30','quantify'),('02:00','skepticism'),
            ('05:30','risk'),('06:30','brief'),('07:00','delivery'),('09:35','execute')]


def tick(desk, now=None):
    now=now or dt.datetime.now(ZoneInfo(desk.config['timezone']))
    day=now.date().isoformat()
    desk.store.put('heartbeat',{'time':utcnow(),'status':'running'})
    for at,stage in SCHEDULE:
        hour,minute=map(int,at.split(':')); due=now.replace(hour=hour,minute=minute,second=0,microsecond=0)
        if now<due: continue
        key=day+':'+stage
        row=desk.store.db.execute('SELECT * FROM jobs WHERE key=?',(key,)).fetchone()
        if row: continue  # Completed, failed, or interrupted: operator reviews before retry.
        desk.store.db.execute('INSERT INTO jobs VALUES(?,?,NULL,NULL)',(key,utcnow()));desk.store.db.commit()
        try:
            if stage=='execute' and (now.weekday()>4 or (now-due).total_seconds()>900):
                desk.store.event('chief-of-staff','execution_skipped',{'reason':'outside scheduled 15-minute window'})
            elif stage=='plan':
                desk.store.event('chief-of-staff','night_plan',{'max_ideas':desk.config['max_ideas'],
                    'owners':['scout','analyst','quant','skeptic','risk'],'mode':'paper only'})
            elif stage=='delivery':
                desk.store.event('chief-of-staff','brief_ready',{'location':'dashboard and desk status; no external message sent'})
            else: getattr(desk,stage)()
            desk.store.db.execute('UPDATE jobs SET finished=? WHERE key=?',(utcnow(),key))
        except Exception as e:
            # Exception classes only: provider responses may contain secrets or signed URLs.
            desk.store.db.execute('UPDATE jobs SET finished=?,error=? WHERE key=?',(utcnow(),type(e).__name__,key))
            desk.store.event('chief-of-staff','job_failed',{'stage':stage,'error':type(e).__name__})
            if stage in ('execute','risk'): desk.halt('scheduled '+stage+' failed; review journal')
        desk.store.db.commit()


def run(desk, mandate_path, interval=30):
    stopped=False
    def stop(*_):
        nonlocal stopped
        stopped=True
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    fingerprint=hashlib.sha256(mandate_path.read_bytes()).hexdigest()
    with desk.store.lease():
        desk.store.event('chief-of-staff','worker_started',{'mode':'paper only'})
        while not stopped:
            if hashlib.sha256(mandate_path.read_bytes()).hexdigest()!=fingerprint:
                desk.halt('mandate changed; review and restart worker');break
            try:
                desk.monitor();tick(desk)
            except Exception as e:
                desk.halt('monitor failure: '+type(e).__name__)
            for _ in range(interval):
                if stopped: break
                time.sleep(1)
        desk.store.put('heartbeat',{'time':utcnow(),'status':'stopped'})
