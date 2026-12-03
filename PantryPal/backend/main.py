from pathlib import Path
from datetime import date
import sqlite3, os, hashlib, secrets, hmac
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException, Request, Response, Depends
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT=Path(__file__).resolve().parents[1]
DB=os.environ.get('PANTRYPAL_DB',str(ROOT/'pantrypal.db'))
THRESHOLD=3
app=FastAPI(title='PantryPal',version='1.0.0')
RECIPES=[
 {'id':'R1','name':'Chicken rice bowl','ingredients':{'rice':150,'tomato':50,'spinach':50,'chicken':100},'allergens':[]},
 {'id':'R2','name':'Peanut rice salad','ingredients':{'rice':150,'peanuts':20},'allergens':['peanuts']},
 {'id':'R3','name':'Spinach rice','ingredients':{'rice':150,'spinach':50},'allergens':[]},
 {'id':'R4','name':'Tomato rice','ingredients':{'rice':150,'tomato':50},'allergens':[]},
]
@contextmanager
def db():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON')
    try:
        yield c; c.commit()
    finally: c.close()
with db() as c:
    c.executescript('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE,password TEXT,allergies TEXT DEFAULT '',diet TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,uid INTEGER REFERENCES users(id));
    CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY,uid INTEGER REFERENCES users(id),name TEXT,grams REAL CHECK(grams>0),expiry TEXT,UNIQUE(uid,name));
    CREATE TABLE IF NOT EXISTS meals(uid INTEGER REFERENCES users(id),day TEXT,slot TEXT,recipe TEXT,PRIMARY KEY(uid,day,slot));''')

def password_hash(password,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+':'+hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),200000).hex()
def user(request:Request):
    with db() as c:
        row=c.execute('SELECT users.* FROM users JOIN sessions ON users.id=sessions.uid WHERE token=?',(request.cookies.get('session',''),)).fetchone()
    if not row: raise HTTPException(401,'Please sign in')
    return dict(row)
def session(response,uid):
    token=secrets.token_urlsafe(32)
    with db() as c: c.execute('INSERT INTO sessions VALUES (?,?)',(token,uid))
    response.set_cookie('session',token,httponly=True,samesite='strict')
class Credentials(BaseModel):
    email:str=Field(min_length=3,max_length=254)
    password:str=Field(min_length=8,max_length=128)
class Preferences(BaseModel):
    allergies:str=Field(default='',max_length=500)
    diet:str=Field(default='',max_length=500)
class Item(BaseModel):
    name:str=Field(min_length=1,max_length=80)
    grams:float=Field(gt=0,le=1000000,allow_inf_nan=False)
    expiry:date
class Meal(BaseModel):
    day:str
    slot:str
    recipe:str
@app.post('/api/register')
def register(a:Credentials,response:Response):
    email=a.email.strip().lower()
    if '@' not in email or '.' not in email.split('@')[-1]: raise HTTPException(400,'Enter a valid email')
    try:
        with db() as c: uid=c.execute('INSERT INTO users(email,password) VALUES (?,?)',(email,password_hash(a.password))).lastrowid
    except sqlite3.IntegrityError: raise HTTPException(409,'Email already registered')
    session(response,uid); return {'email':email}
@app.post('/api/login')
def login(a:Credentials,response:Response):
    with db() as c: row=c.execute('SELECT * FROM users WHERE email=?',(a.email.strip().lower(),)).fetchone()
    if not row or not hmac.compare_digest(row['password'],password_hash(a.password,row['password'].split(':')[0])): raise HTTPException(401,'Invalid email or password')
    session(response,row['id']); return {'email':row['email']}
@app.post('/api/logout')
def logout(request:Request,response:Response):
    with db() as c: c.execute('DELETE FROM sessions WHERE token=?',(request.cookies.get('session',''),))
    response.delete_cookie('session'); return {'ok':True}
@app.put('/api/preferences')
def prefs(a:Preferences,u=Depends(user)):
    with db() as c: c.execute('UPDATE users SET allergies=?,diet=? WHERE id=?',(a.allergies.lower(),a.diet,u['id']))
    return {'ok':True}
@app.post('/api/items')
def add(a:Item,u=Depends(user)):
    name=a.name.strip().lower()
    if not name: raise HTTPException(400,'Name required')
    try:
        with db() as c: c.execute('INSERT INTO items(uid,name,grams,expiry) VALUES (?,?,?,?)',(u['id'],name,a.grams,a.expiry.isoformat()))
    except sqlite3.IntegrityError: raise HTTPException(409,'Item already exists')
    return {'ok':True}
@app.put('/api/items/{iid}')
def edit(iid:int,a:Item,u=Depends(user)):
    name=a.name.strip().lower()
    if not name: raise HTTPException(400,'Name required')
    try:
        with db() as c:
            if not c.execute('UPDATE items SET name=?,grams=?,expiry=? WHERE id=? AND uid=?',(name,a.grams,a.expiry.isoformat(),iid,u['id'])).rowcount: raise HTTPException(404,'Item not found')
    except sqlite3.IntegrityError: raise HTTPException(409,'Item already exists')
    return {'ok':True}
@app.delete('/api/items/{iid}')
def delete(iid:int,u=Depends(user)):
    with db() as c:
        if not c.execute('DELETE FROM items WHERE id=? AND uid=?',(iid,u['id'])).rowcount: raise HTTPException(404,'Item not found')
    return {'ok':True}
def classify(expiry,today):
    days=(date.fromisoformat(expiry)-today).days
    return 'Expired' if days<0 else 'Due today' if days==0 else 'Upcoming' if days<=THRESHOLD else 'Fresh'
def allergen_set(text):
    return {('peanuts' if x.strip().lower()=='peanut' else x.strip().lower()) for x in text.split(',') if x.strip()}
def safe(r,u): return not allergen_set(u['allergies']).intersection(r['allergens'])
def recommendations(items,u):
    usable={i['name']:i for i in items if i['status']!='Expired'}
    result=[]
    for r in RECIPES:
        if not safe(r,u): continue
        matched=[n for n,g in r['ingredients'].items() if n in usable and usable[n]['grams']>=g]
        near=sum(usable[n]['status'] in ('Due today','Upcoming') for n in matched)
        result.append(dict(r,score=round(100*len(matched)/len(r['ingredients']),2),near=near))
    return sorted(result,key=lambda r:(-r['score'],-r['near'],r['id']))
@app.post('/api/meals')
def plan(a:Meal,u=Depends(user)):
    if a.day not in ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'] or a.slot not in ['Lunch','Dinner']: raise HTTPException(400,'Invalid slot')
    r=next((r for r in RECIPES if r['id']==a.recipe),None)
    if not r or not safe(r,u): raise HTTPException(400,'Recipe unavailable or contains an allergen')
    with db() as c: c.execute('INSERT OR REPLACE INTO meals VALUES (?,?,?,?)',(u['id'],a.day,a.slot,a.recipe))
    return {'ok':True}
@app.delete('/api/meals/{day}/{slot}')
def unplan(day:str,slot:str,u=Depends(user)):
    with db() as c: c.execute('DELETE FROM meals WHERE uid=? AND day=? AND slot=?',(u['id'],day,slot))
    return {'ok':True}
@app.get('/api/state')
def state(u=Depends(user)):
    with db() as c:
        items=[dict(i) for i in c.execute('SELECT id,name,grams,expiry FROM items WHERE uid=? ORDER BY name',(u['id'],))]
        meals=[dict(i) for i in c.execute('SELECT day,slot,recipe FROM meals WHERE uid=? ORDER BY day,slot',(u['id'],))]
    today=date.today()
    for i in items: i['status']=classify(i['expiry'],today)
    recs=recommendations(items,u)
    need={}; available={i['name']:i['grams'] for i in items if i['status']!='Expired'}
    for m in meals:
        r=next(r for r in RECIPES if r['id']==m['recipe']); m['name']=r['name']; m['safe']=safe(r,u)
        for n,g in r['ingredients'].items(): need[n]=need.get(n,0)+g
    shopping=[{'name':n,'grams':round(g-available.get(n,0),2)} for n,g in sorted(need.items()) if g>available.get(n,0)]
    total=sum(i['grams'] for i in items); expired=sum(i['grams'] for i in items if i['status']=='Expired')
    return {'email':u['email'],'allergies':u['allergies'],'diet':u['diet'],'items':items,'recipes':recs,'meals':meals,'shopping':shopping,'waste':{'expired_grams':expired,'total_grams':total,'percent':round(100*expired/total,2) if total else 0},'today':today.isoformat(),'threshold':THRESHOLD}
app.mount('/',StaticFiles(directory=ROOT/'frontend',html=True),name='frontend')
