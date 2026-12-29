import os, sqlite3
from pathlib import Path
from datetime import datetime, timezone
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from pwdlib import PasswordHash
from jinja2 import Environment, FileSystemLoader, select_autoescape

load_dotenv()
BASE=Path(__file__).resolve().parent
DB=os.getenv('DATABASE_PATH',str(BASE.parent/'portal.db'))
SECRET=os.getenv('SESSION_SECRET','CHANGE_ME_TO_A_LONG_RANDOM_SECRET_BEFORE_DEPLOYMENT')
ADMIN=os.getenv('ADMIN_USERNAME','founder')
ADMIN_PASS=os.getenv('ADMIN_PASSWORD','ChangeThisStrongPassword123!')
COOKIE_SECURE=os.getenv('COOKIE_SECURE','false').lower()=='true'
app=FastAPI(title='LifeBridge AI | Private Team Portal')
app.add_middleware(SessionMiddleware,secret_key=SECRET,same_site='lax',https_only=COOKIE_SECURE,max_age=60*60*8)
app.mount('/static',StaticFiles(directory=BASE/'static'),name='static')
tpl=Environment(loader=FileSystemLoader(BASE/'templates'),autoescape=select_autoescape(['html']))
hasher=PasswordHash.recommended()
ROLES=('Admin','Team Head','Developer','Researcher','Designer','Member')
STATUSES=('Pending','In Progress','Under Review','Completed')
def now(): return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
def conn():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
def init():
    with conn() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,username TEXT UNIQUE NOT NULL,full_name TEXT NOT NULL,email TEXT,role TEXT NOT NULL,password_hash TEXT NOT NULL,active INTEGER DEFAULT 1,created_at TEXT);
        CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY,title TEXT NOT NULL,details TEXT,assigned_to INTEGER NOT NULL,due_date TEXT,status TEXT DEFAULT 'Pending',created_at TEXT,updated_at TEXT);
        CREATE TABLE IF NOT EXISTS announcements(id INTEGER PRIMARY KEY,title TEXT,body TEXT,created_at TEXT,author TEXT);
        CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY,actor TEXT,action TEXT,created_at TEXT);
        CREATE TABLE IF NOT EXISTS meetings(id INTEGER PRIMARY KEY,title TEXT,agenda TEXT,meeting_at TEXT,link TEXT,created_at TEXT,author TEXT);
        CREATE TABLE IF NOT EXISTS ideas(id INTEGER PRIMARY KEY,title TEXT,description TEXT,submitted_by TEXT,status TEXT DEFAULT 'New',created_at TEXT);
        ''')
        if not c.execute('SELECT id FROM users WHERE username=?',(ADMIN,)).fetchone():
            c.execute('INSERT INTO users(username,full_name,email,role,password_hash,active,created_at) VALUES(?,?,?,?,?,?,?)',(ADMIN,'LifeBridge AI Founder',os.getenv('ADMIN_EMAIL',''),'Admin',hasher.hash(ADMIN_PASS),1,now()))
def log(actor,action):
    with conn() as c:c.execute('INSERT INTO activity(actor,action,created_at) VALUES(?,?,?)',(actor,action,now()))
def who(req):
    uid=req.session.get('uid')
    if not uid:return None
    with conn() as c:return c.execute('SELECT * FROM users WHERE id=? AND active=1',(uid,)).fetchone()
def page(req, name, **kw):
    html = tpl.get_template(name).render(
        request=req,
        user=who(req),
        **kw
    )
    return HTMLResponse(content=html)
def auth(req):
    u=who(req)
    if not u:raise HTTPException(401,'Please log in')
    return u
def admin(req):
    u=auth(req)
    if u['role']!='Admin':raise HTTPException(403,'Admin access required')
    return u
@app.on_event('startup')
def startup():init()
@app.get('/')
def root(req:Request):return RedirectResponse('/dashboard' if who(req) else '/login',303)
@app.get('/login')
def login_page(req:Request):return page(req,'login.html',error=None)
@app.post('/login')
def login(req:Request,username:str=Form(...),password:str=Form(...)):
    with conn() as c:u=c.execute('SELECT * FROM users WHERE username=? AND active=1',(username.strip(),)).fetchone()
    if not u or not hasher.verify(password,u['password_hash']):return page(req,'login.html',error='Invalid username or password, or account disabled.')
    req.session.clear();req.session['uid']=u['id'];log(u['username'],'Signed in')
    return RedirectResponse('/dashboard',303)
@app.post('/logout')
def logout(req:Request):req.session.clear();return RedirectResponse('/login',303)
@app.get('/dashboard')
def dashboard(req:Request):
    u=auth(req)
    with conn() as c:
        notices=c.execute('SELECT * FROM announcements ORDER BY id DESC LIMIT 6').fetchall()
        if u['role']=='Admin':
            tasks=c.execute('SELECT tasks.*,users.full_name AS member FROM tasks JOIN users ON users.id=tasks.assigned_to ORDER BY tasks.id DESC').fetchall()
            members=c.execute('SELECT * FROM users ORDER BY id DESC').fetchall()
            counts=[c.execute("SELECT COUNT(*) FROM users WHERE role!='Admin'").fetchone()[0],c.execute('SELECT COUNT(*) FROM users WHERE active=1').fetchone()[0],c.execute('SELECT COUNT(*) FROM tasks').fetchone()[0],c.execute("SELECT COUNT(*) FROM tasks WHERE status!='Completed'").fetchone()[0]]
        else:
            tasks=c.execute('SELECT * FROM tasks WHERE assigned_to=? ORDER BY id DESC',(u['id'],)).fetchall();members=[];counts=[]
        meetings=c.execute('SELECT * FROM meetings ORDER BY meeting_at DESC LIMIT 5').fetchall()
    return page(req,'dashboard.html',tasks=tasks,members=members,announcements=notices,counts=counts,meetings=meetings,roles=ROLES,statuses=STATUSES)
@app.post('/admin/members')
def add_member(req:Request,username:str=Form(...),full_name:str=Form(...),email:str=Form(''),role:str=Form('Member'),password:str=Form(...)):
    a=admin(req)
    if role not in ROLES or role=='Admin':role='Member'
    if len(password)<12:raise HTTPException(400,'Password must be at least 12 characters.')
    try:
        with conn() as c:c.execute('INSERT INTO users(username,full_name,email,role,password_hash,active,created_at) VALUES(?,?,?,?,?,?,?)',(username.strip(),full_name.strip(),email.strip(),role,hasher.hash(password),1,now()))
    except sqlite3.IntegrityError:raise HTTPException(400,'Username already exists.')
    log(a['username'],'Created account '+username.strip());return RedirectResponse('/dashboard',303)
@app.post('/admin/member/{mid}/toggle')
def toggle(req:Request,mid:int):
    a=admin(req)
    with conn() as c:
        target=c.execute('SELECT * FROM users WHERE id=?',(mid,)).fetchone()
        if not target or target['role']=='Admin':raise HTTPException(404,'Member not found.')
        c.execute('UPDATE users SET active=1-active WHERE id=?',(mid,))
    log(a['username'],'Changed member access '+str(mid));return RedirectResponse('/dashboard',303)
@app.post('/admin/member/{mid}/role')
def change_role(req:Request,mid:int,role:str=Form(...)):
    a=admin(req)
    if role not in ROLES or role=='Admin':raise HTTPException(400,'Invalid role.')
    with conn() as c:
        target=c.execute('SELECT id FROM users WHERE id=? AND role!=\'Admin\'',(mid,)).fetchone()
        if not target:raise HTTPException(404,'Member not found.')
        c.execute('UPDATE users SET role=? WHERE id=?',(role,mid))
    log(a['username'],f'Changed role for member {mid} to {role}');return RedirectResponse('/dashboard',303)
@app.post('/admin/tasks')
def task(req:Request,title:str=Form(...),details:str=Form(...),assigned_to:int=Form(...),due_date:str=Form('')):
    a=admin(req)
    with conn() as c:
        target=c.execute('SELECT id FROM users WHERE id=? AND active=1 AND role!=\'Admin\'',(assigned_to,)).fetchone()
        if not target:raise HTTPException(400,'Select an active member.')
        c.execute('INSERT INTO tasks(title,details,assigned_to,due_date,created_at,updated_at) VALUES(?,?,?,?,?,?)',(title.strip(),details.strip(),assigned_to,due_date,now(),now()))
    log(a['username'],'Assigned task '+title.strip());return RedirectResponse('/dashboard',303)
@app.post('/task/{tid}/status')
def status(req:Request,tid:int,status:str=Form(...)):
    u=auth(req)
    if status not in STATUSES:raise HTTPException(400,'Invalid status')
    with conn() as c:
        t=c.execute('SELECT * FROM tasks WHERE id=?',(tid,)).fetchone()
        if not t or (u['role']!='Admin' and t['assigned_to']!=u['id']):raise HTTPException(403,'Not allowed')
        if u['role']!='Admin' and status=='Completed':status='Under Review'
        c.execute('UPDATE tasks SET status=?,updated_at=? WHERE id=?',(status,now(),tid))
    log(u['username'],f'Updated task {tid}: {status}');return RedirectResponse('/dashboard',303)
@app.post('/admin/announcements')
def announcement(req:Request,title:str=Form(...),body:str=Form(...)):
    a=admin(req)
    with conn() as c:c.execute('INSERT INTO announcements(title,body,created_at,author) VALUES(?,?,?,?)',(title.strip(),body.strip(),now(),a['full_name']))
    log(a['username'],'Posted announcement '+title.strip());return RedirectResponse('/dashboard',303)
@app.post('/admin/meetings')
def meeting(req:Request,title:str=Form(...),agenda:str=Form(...),meeting_at:str=Form(...),link:str=Form('')):
    a=admin(req)
    with conn() as c:c.execute('INSERT INTO meetings(title,agenda,meeting_at,link,created_at,author) VALUES(?,?,?,?,?,?)',(title.strip(),agenda.strip(),meeting_at,link.strip(),now(),a['full_name']))
    log(a['username'],'Scheduled meeting '+title.strip());return RedirectResponse('/dashboard',303)
@app.post('/ideas')
def idea(req:Request,title:str=Form(...),description:str=Form(...)):
    u=auth(req)
    with conn() as c:c.execute('INSERT INTO ideas(title,description,submitted_by,created_at) VALUES(?,?,?,?)',(title.strip(),description.strip(),u['full_name'],now()))
    log(u['username'],'Submitted an idea: '+title.strip());return RedirectResponse('/dashboard',303)
@app.get('/profile')
def profile(req:Request):return page(req,'profile.html',error=None,success=None)
@app.post('/profile')
def update_profile(req:Request,full_name:str=Form(...),email:str=Form(''),new_password:str=Form('')):
    u=auth(req)
    if new_password and len(new_password)<12:return page(req,'profile.html',error='New password must be at least 12 characters.',success=None)
    with conn() as c:
        if new_password:c.execute('UPDATE users SET full_name=?,email=?,password_hash=? WHERE id=?',(full_name.strip(),email.strip(),hasher.hash(new_password),u['id']))
        else:c.execute('UPDATE users SET full_name=?,email=? WHERE id=?',(full_name.strip(),email.strip(),u['id']))
    log(u['username'],'Updated profile');return page(req,'profile.html',error=None,success='Profile updated successfully.')
@app.get('/admin/activity')
def activity(req:Request):
    admin(req)
    with conn() as c:rows=c.execute('SELECT * FROM activity ORDER BY id DESC LIMIT 150').fetchall()
    return page(req,'activity.html',rows=rows)
@app.get('/admin/ideas')
def ideas(req:Request):
    admin(req)
    with conn() as c:rows=c.execute('SELECT * FROM ideas ORDER BY id DESC').fetchall()
    return page(req,'ideas.html',rows=rows)
@app.post('/admin/idea/{iid}/status')
def idea_status(req:Request,iid:int,status:str=Form(...)):
    a=admin(req)
    if status not in ('New','Reviewing','Accepted','Declined'):raise HTTPException(400,'Invalid status')
    with conn() as c:c.execute('UPDATE ideas SET status=? WHERE id=?',(status,iid))
    log(a['username'],f'Updated idea {iid}: {status}');return RedirectResponse('/admin/ideas',303)
