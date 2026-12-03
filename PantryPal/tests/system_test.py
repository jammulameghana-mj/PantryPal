"""Browser system tests of the live React/FastAPI/SQLite application."""
import os,sys,subprocess,tempfile,time,json,urllib.request,traceback,shutil,platform,sqlite3
from pathlib import Path
from datetime import date,timedelta,datetime,timezone
from importlib.metadata import version
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/'evidence'/'browser'; OUT.mkdir(parents=True,exist_ok=True)
BASE='http://127.0.0.1:8765'; PW='DemoTest2026!'; TODAY=date.today(); results=[]
def exp(n): return (TODAY+timedelta(days=n)).isoformat()
def text(p,s,v): expect(p.locator(s)).to_contain_text(v)
def row(p,s,n): return p.locator(s+' tbody tr').filter(has_text=n)
def fill(p,f,n,v): p.locator(f+' [name='+n+']').fill(str(v))
def click(p,n): p.get_by_role('button',name=n,exact=True).click()
def auth(p,email,reg=True,password=PW):
    f='#auth-'+('register' if reg else 'login'); expect(p.locator('form')).to_be_visible()
    if not p.locator(f).count(): click(p,'Create account' if reg else 'Back to sign in')
    fill(p,f,'email',email); fill(p,f,'password',password); p.locator(f+' button[type=submit]').click()
    if password==PW: expect(p.locator('#account')).to_have_text(email)
def logout(p): click(p,'Log out'); expect(p.locator('#account')).to_have_count(0)
def add(p,n,g,d):
    f='#item-new'; fill(p,f,'name',n); fill(p,f,'grams',g); fill(p,f,'expiry',exp(d)); click(p,'Add item'); expect(row(p,'#pantry',n)).to_be_visible()
def prefs(p,a):
    fill(p,'#prefs','allergies',a); click(p,'Save preferences'); expect(p.locator('#recipes')).not_to_contain_text('Peanut rice salad')
def plan(p,r,d,s):
    for n,v in [('recipe',r),('day',d),('slot',s)]: p.locator('#meal [name='+n+']').select_option(v)
    click(p,'Schedule meal'); expect(row(p,'#meals',d)).to_contain_text(s)
def reload(p): p.reload(); expect(p.locator('#account')).to_be_visible()
def seed(p): add(p,'rice',200,10); add(p,'tomato',100,10); add(p,'spinach',100,10)
def shopping(p): click(p,'Generate shopping list'); p.wait_for_timeout(100)
def case(n,p,email):
    auth(p,email)
    if n==1: logout(p); auth(p,email,False); return 'Registration and subsequent login opened authenticated home.'
    if n==2:
        logout(p); auth(p,email,False,'WrongPass123'); text(p,'[role=alert]','Invalid email or password'); expect(p.locator('#pantry')).to_have_count(0); assert p.request.get(BASE+'/api/state').status==401; return 'Wrong password rejected; private endpoint HTTP 401.'
    if n==3:
        prefs(p,'peanut'); reload(p); expect(p.locator('#prefs [name=allergies]')).to_have_value('peanut'); return 'Peanut allergy persisted after reload.'
    if n in (4,5,6,7):
        add(p,'rice',200,10); expect(row(p,'#pantry','rice')).to_contain_text('200'); expect(row(p,'#pantry','rice')).to_contain_text(exp(10))
        if n==4: return f'Rice displayed as 200 g, expiry {exp(10)}.'
        if n in (5,6):
            click(p,'Edit rice'); p.locator('form[id^=item-] [name=grams]').fill('150' if n==5 else '-1'); click(p,'Save item')
            if n==5:
                expect(row(p,'#pantry','rice')).to_contain_text('150'); reload(p); expect(row(p,'#pantry','rice')).to_have_count(1); expect(row(p,'#pantry','rice')).to_contain_text('150'); return 'Rice updated to 150 g; one row after reload.'
            text(p,'[role=alert]','Invalid input'); expect(row(p,'#pantry','rice')).to_contain_text('200'); return 'Negative quantity rejected; original 200 g unchanged.'
        click(p,'Delete rice'); expect(row(p,'#pantry','rice')).to_have_count(0); reload(p); expect(row(p,'#pantry','rice')).to_have_count(0); return 'Rice deleted and absent after reload.'
    if n==8:
        for name,days in [('old',-1),('today',0),('threshold',3),('later',4)]: add(p,name,100,days)
        for name,status in [('old','Expired'),('today','Due today'),('threshold','Upcoming')]: expect(p.locator('#alerts tbody tr').filter(has=p.get_by_role('cell', name=name, exact=True))).to_contain_text(status)
        expect(row(p,'#alerts','later')).to_have_count(0); expect(row(p,'#pantry','later')).to_contain_text('Fresh'); return 'D−1 Expired; D Due today; D+3 Upcoming; D+4 Fresh, no alert.'
    if n==9: seed(p); expect(row(p,'#recipes','Chicken rice bowl')).to_contain_text('75%'); return 'R1 match displayed 75% (3/4).'
    if n==10: text(p,'#recipes','Peanut rice salad'); prefs(p,'peanuts'); return 'R2 visible before allergy setting; excluded afterward.'
    if n==11:
        add(p,'rice',200,10); add(p,'tomato',100,10); add(p,'spinach',100,3); a=p.locator('#recipes tbody tr').all_text_contents(); assert 'Spinach rice' in a[0] and '100%' in a[0] and 'Tomato rice' in a[1] and '100%' in a[1],a; return 'R3 and R4 both 100%; near-expiry spinach recipe ranked first.'
    if n==12:
        seed(p); plan(p,'R1','Monday','Lunch'); plan(p,'R4','Tuesday','Dinner'); reload(p); expect(row(p,'#meals','Monday')).to_contain_text('Chicken rice bowl'); expect(row(p,'#meals','Tuesday')).to_contain_text('Tomato rice'); expect(row(p,'#pantry','rice')).to_contain_text('200'); return 'Both meal slots persisted; rice remained 200 g.'
    if n==13: seed(p); plan(p,'R1','Monday','Lunch'); shopping(p); expect(row(p,'#shopping','chicken')).to_contain_text('100'); return 'Chicken shortage of 100 g displayed.'
    if n==14:
        seed(p); plan(p,'R3','Monday','Lunch'); plan(p,'R4','Tuesday','Dinner'); shopping(p); expect(row(p,'#shopping','rice')).to_have_count(1); expect(row(p,'#shopping','rice')).to_contain_text('100'); expect(row(p,'#pantry','rice')).to_contain_text('200'); return 'One rice shortage of 100 g (300−200); stock unchanged.'
    if n==15:
        add(p,'rice',200,10); add(p,'spinach',100,-1); text(p,'#dashboard','33.33%'); expect(row(p,'#alerts','spinach')).to_contain_text('Expired'); p.screenshot(path=str(OUT/'ST-15-before.png'),full_page=True); click(p,'Delete spinach'); expect(row(p,'#pantry','spinach')).to_have_count(0); reload(p); text(p,'#dashboard','0%'); text(p,'#dashboard','200 g'); return 'Expired 100/300 g = 33.33%; removal reduced estimate to 0/200 g = 0%.'
    if n==16:
        prefs(p,'peanuts'); add(p,'rice',200,2); add(p,'tomato',100,10); add(p,'spinach',100,10); expect(row(p,'#alerts','rice')).to_contain_text('Upcoming'); expect(p.locator('#recipes')).not_to_contain_text('Peanut rice salad'); plan(p,'R1','Monday','Lunch'); shopping(p); expect(row(p,'#shopping','chicken')).to_contain_text('100'); reload(p); expect(row(p,'#pantry','rice')).to_contain_text('200'); expect(row(p,'#meals','Monday')).to_contain_text('Chicken rice bowl'); expect(row(p,'#shopping','chicken')).to_contain_text('100'); return 'Complete workflow persisted; chicken shortage 100 g; rice 200 g unchanged.'
    if n==17:
        add(p,'rice',200,10); iid=p.request.get(BASE+'/api/state').json()['items'][0]['id']; logout(p); auth(p,'b-'+email); expect(row(p,'#pantry','rice')).to_have_count(0); assert p.request.delete(BASE+f'/api/items/{iid}').status==404; logout(p); auth(p,email,False); expect(row(p,'#pantry','rice')).to_contain_text('200'); logout(p); auth(p,'b-'+email,False); return 'B saw no A inventory; cross-account delete HTTP 404; A rice intact.'
def wait():
    for _ in range(100):
        try: urllib.request.urlopen(BASE,timeout=1).close(); return
        except Exception: time.sleep(.1)
    raise RuntimeError('Server not ready')
def main():
    with tempfile.TemporaryDirectory() as temp, open(OUT/'server.log','w') as log:
        env=dict(os.environ,PANTRYPAL_DB=str(Path(temp)/'test.db')); cmd=[sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8765']; proc=subprocess.Popen(cmd,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            wait()
            with sync_playwright() as pw:
                exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'); browser=pw.chromium.launch(executable_path=exe or None,headless=True,args=['--no-sandbox']); bver=browser.version
                for n in range(1,18):
                    ctx=browser.new_context(viewport={'width':1280,'height':1000}); p=ctx.new_page(); p.set_default_timeout(3000); errors=[]; p.on('pageerror',lambda e:errors.append(str(e))); p.goto(BASE); ident=f'ST-{n:02}'; start=time.monotonic()
                    try: actual=case(n,p,f'a{n}@example.test'); assert not errors,errors; status='PASS'
                    except Exception as e: actual=str(e); status='FAIL'; traceback.print_exc()
                    p.screenshot(path=str(OUT/(ident+'.png')),full_page=True); ctx.close(); results.append(dict(id=ident,status=status,actual=actual,screenshot=ident+'.png',seconds=round(time.monotonic()-start,2))); print(ident,status,actual,flush=True)
                browser.close()
                (OUT/'results.json').write_text(json.dumps(results,indent=2)); versions={'python':platform.python_version(),'sqlite':sqlite3.sqlite_version,'os':platform.platform(),'fastapi':version('fastapi'),'uvicorn':version('uvicorn'),'pydantic':version('pydantic'),'playwright':version('playwright'),'chromium':bver,'react':'16.0.0','react_dom':'16.0.1','test_date':TODAY.isoformat(),'timestamp_utc':datetime.now(timezone.utc).isoformat()}; (OUT/'versions.json').write_text(json.dumps(versions,indent=2))
                if results[15]['status']=='PASS':
                    proc.terminate(); proc.wait(timeout=10); proc=subprocess.Popen(cmd,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT); wait(); browser=pw.chromium.launch(executable_path=exe or None,headless=True,args=['--no-sandbox']); p=browser.new_page(); p.goto(BASE); auth(p,'a16@example.test',False); text(p,'#pantry','rice'); text(p,'#meals','Chicken rice bowl'); p.screenshot(path=str(OUT/'restart-persistence.png'),full_page=True); browser.close(); (OUT/'restart-persistence.txt').write_text('PASS: data remained after Uvicorn restart with the same SQLite DB.\n')
            print(f'{sum(r["status"]=="PASS" for r in results)}/17 passed')
        finally: proc.terminate(); proc.wait(timeout=10)
    return int(any(r['status']!='PASS' for r in results))
if __name__=='__main__': sys.exit(main())
