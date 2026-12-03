"""Live HTTP integration checks mapped to the original ST-01–ST-17 cases."""
import os,sys,subprocess,tempfile,time,json,urllib.request,traceback,platform,sqlite3,hashlib
from pathlib import Path
from datetime import date,timedelta,datetime,timezone
from importlib.metadata import version
import httpx
ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/'evidence'; OUT.mkdir(exist_ok=True)
BASE='http://127.0.0.1:8765'; PW='DemoTest2026!'; TODAY=date.today(); results=[]
def exp(n): return (TODAY+timedelta(days=n)).isoformat()
class Client:
    def __init__(self): self.c=httpx.Client(base_url=BASE,trust_env=False); self.trace=[]
    def req(self,method,path,body=None,status=200):
        r=self.c.request(method,'/api/'+path,json=body); payload=r.json(); safe_body={k:('[redacted]' if k=='password' else v) for k,v in (body or {}).items()}; self.trace.append({'method':method,'path':path,'input':safe_body,'status':r.status_code,'response':payload}); assert r.status_code==status,(r.status_code,payload); return payload
    def register(self,email): return self.req('POST','register',dict(email=email,password=PW))
    def login(self,email,password=PW,status=200): return self.req('POST','login',dict(email=email,password=password),status)
    def logout(self): self.req('POST','logout')
    def state(self): return self.req('GET','state')
    def add(self,n,g,d): self.req('POST','items',dict(name=n,grams=g,expiry=exp(d)))
    def item(self,n): return next(x for x in self.state()['items'] if x['name']==n)
    def prefs(self,a): self.req('PUT','preferences',dict(allergies=a,diet=''))
    def plan(self,r,d,s): self.req('POST','meals',dict(recipe=r,day=d,slot=s))
    def seed(self): self.add('rice',200,10); self.add('tomato',100,10); self.add('spinach',100,10)
def case(n,c,email):
    c.register(email)
    if n==1: c.logout(); c.login(email); assert c.state()['email']==email; return 'Registration and login returned authenticated account state.'
    if n==2: c.logout(); c.login(email,'WrongPass123',401); c.req('GET','state',status=401); return 'Invalid password and private state both HTTP 401.'
    if n==3: c.prefs('peanut'); c.logout(); c.login(email); assert c.state()['allergies']=='peanut'; return 'Peanut allergy persisted after fresh login.'
    if n in (4,5,6,7):
        c.add('rice',200,10); i=c.item('rice'); assert i['grams']==200 and i['expiry']==exp(10); path=f'items/{i["id"]}'
        if n==4: return f'Rice state: 200 g, expiry {exp(10)}.'
        if n in (5,6):
            c.req('PUT',path,dict(name='rice',grams=150 if n==5 else -1,expiry=exp(10)),200 if n==5 else 422); c.logout(); c.login(email); items=c.state()['items']; assert len(items)==1 and items[0]['grams']==(150 if n==5 else 200); return '150 g persisted; one item.' if n==5 else 'Negative quantity HTTP 422; original 200 g persisted.'
        c.req('DELETE',path); c.logout(); c.login(email); assert c.state()['items']==[]; return 'Deleted rice absent after fresh login.'
    if n==8:
        for name,days in [('old',-1),('today',0),('threshold',3),('later',4)]: c.add(name,100,days)
        assert {i['name']:i['status'] for i in c.state()['items']}=={'old':'Expired','today':'Due today','threshold':'Upcoming','later':'Fresh'}; return 'D−1 Expired; D Due today; D+3 Upcoming; D+4 Fresh.'
    if n==9: c.seed(); assert next(r for r in c.state()['recipes'] if r['id']=='R1')['score']==75; return 'R1 score 75% (3/4).'
    if n==10: assert 'R2' in [r['id'] for r in c.state()['recipes']]; c.prefs('peanuts'); assert 'R2' not in [r['id'] for r in c.state()['recipes']]; c.req('POST','meals',dict(recipe='R2',day='Monday',slot='Lunch'),400); return 'R2 excluded after allergy preference; unsafe scheduling HTTP 400.'
    if n==11:
        c.add('rice',200,10); c.add('tomato',100,10); c.add('spinach',100,3); r=c.state()['recipes']; assert [x['id'] for x in r[:2]]==['R3','R4'] and r[0]['score']==r[1]['score']==100; return 'Both 100%; near-expiry spinach R3 ranked ahead of R4.'
    if n==12:
        c.seed(); c.plan('R1','Monday','Lunch'); c.plan('R4','Tuesday','Dinner'); c.logout(); c.login(email); s=c.state(); assert {(m['day'],m['slot'],m['recipe']) for m in s['meals']}=={('Monday','Lunch','R1'),('Tuesday','Dinner','R4')}; assert c.item('rice')['grams']==200; return 'Both slots persisted; rice remained 200 g.'
    if n==13: c.seed(); c.plan('R1','Monday','Lunch'); assert c.state()['shopping']==[{'name':'chicken','grams':100}]; return 'Chicken shortage 100 g.'
    if n==14: c.seed(); c.plan('R3','Monday','Lunch'); c.plan('R4','Tuesday','Dinner'); assert c.state()['shopping']==[{'name':'rice','grams':100}]; assert c.item('rice')['grams']==200; return 'One rice shortage 100 g (300−200); stock unchanged.'
    if n==15:
        c.add('rice',200,10); c.add('spinach',100,-1); assert c.state()['waste']=={'expired_grams':100,'total_grams':300,'percent':33.33}; i=c.item('spinach'); assert i['status']=='Expired'; c.req('DELETE',f'items/{i["id"]}'); assert c.state()['waste']=={'expired_grams':0,'total_grams':200,'percent':0}; return '100/300 g = 33.33%; after removal 0/200 = 0%.'
    if n==16:
        c.prefs('peanuts'); c.add('rice',200,2); c.add('tomato',100,10); c.add('spinach',100,10); assert c.item('rice')['status']=='Upcoming'; assert 'R2' not in [r['id'] for r in c.state()['recipes']]; c.plan('R1','Monday','Lunch'); c.logout(); c.login(email); s=c.state(); assert s['shopping']==[{'name':'chicken','grams':100}] and s['meals'][0]['recipe']=='R1' and c.item('rice')['grams']==200; return 'Account → inventory → alert → safe recipe → meal → shopping persisted; stock unchanged.'
    if n==17:
        c.add('rice',200,10); i=c.item('rice'); c.logout(); c.register('b-'+email); assert not c.state()['items']; c.req('DELETE',f'items/{i["id"]}',status=404); c.req('PUT',f'items/{i["id"]}',dict(name='rice',grams=1,expiry=exp(10)),404); c.logout(); c.login(email); assert c.item('rice')['grams']==200; return 'B had no A inventory; cross-account delete/update HTTP 404; A stock intact.'
def wait():
    for _ in range(100):
        try: urllib.request.urlopen(BASE,timeout=1).close(); return
        except Exception: time.sleep(.1)
    raise RuntimeError('Server not ready')
def main():
    with tempfile.TemporaryDirectory() as temp, open(OUT/'server.log','w') as log:
        env=dict(os.environ,PANTRYPAL_DB=str(Path(temp)/'test.db')); cmd=[sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8765']; proc=subprocess.Popen(cmd,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            wait(); static={}
            for p in ['/', '/app.js','/style.css','/vendor/react.production.min.js','/vendor/react-dom.production.min.js']:
                r=httpx.get(BASE+p,trust_env=False); assert r.status_code==200; static[p]={'http':r.status_code,'bytes':len(r.content),'sha256':hashlib.sha256(r.content).hexdigest()}
            (OUT/'static-assets.json').write_text(json.dumps(static,indent=2))
            for n in range(1,18):
                c=Client(); ident=f'ST-{n:02}'
                try: actual=case(n,c,f'a{n}@example.test'); status='PASS'
                except Exception as e: actual=repr(e); status='FAIL'; traceback.print_exc()
                (OUT/(ident+'.json')).write_text(json.dumps(c.trace,indent=2)); c.c.close(); results.append(dict(id=ident,api_status=status,browser_status='BLOCKED',actual=actual,evidence=ident+'.json')); print(ident,status,actual,flush=True)
            proc.terminate(); proc.wait(timeout=10); proc=subprocess.Popen(cmd,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT); wait(); c=Client(); c.login('a16@example.test'); assert c.item('rice')['grams']==200 and c.state()['meals'][0]['recipe']=='R1'; (OUT/'restart-persistence.json').write_text(json.dumps(c.trace,indent=2)); c.c.close()
            versions={'python':platform.python_version(),'sqlite':sqlite3.sqlite_version,'os':platform.platform(),'fastapi':version('fastapi'),'uvicorn':version('uvicorn'),'pydantic':version('pydantic'),'httpx':version('httpx'),'playwright':version('playwright'),'chromium':subprocess.check_output(['chromium','--version'],text=True).strip(),'react':'16.0.0','react_dom':'16.0.1','test_date':TODAY.isoformat(),'timestamp_utc':datetime.now(timezone.utc).isoformat()}; (OUT/'versions.json').write_text(json.dumps(versions,indent=2)); (OUT/'results.json').write_text(json.dumps(results,indent=2)); print(f'{sum(r["api_status"]=="PASS" for r in results)}/17 API integration checks passed; browser tests blocked.')
        finally: proc.terminate(); proc.wait(timeout=10)
    return int(any(r['api_status']!='PASS' for r in results))
if __name__=='__main__': sys.exit(main())
