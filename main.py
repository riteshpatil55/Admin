from fastapi import FastAPI, Request, Form, Depends, HTTPException, status
from fastapi.responses import RedirectResponse, HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from passlib.context import CryptContext
import sqlite3, os, csv, io, requests, json, datetime
from typing import Optional

# Config
DB_PATH = 'admin.db'
VOICE_API_BASE = os.environ.get('VOICE_API_BASE','http://localhost:5001')

app = FastAPI()
app.mount('/static', StaticFiles(directory='static'), name='static')
templates = Jinja2Templates(directory='templates')
pwd_ctx = CryptContext(schemes=['bcrypt'], deprecated='auto')

# --- Database helpers ---
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    if not os.path.exists(DB_PATH):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute('''CREATE TABLE admins (id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT)''')
        cur.execute('''CREATE TABLE classes (id INTEGER PRIMARY KEY, class_code TEXT UNIQUE, class_name TEXT)''')
        cur.execute('''CREATE TABLE students (id INTEGER PRIMARY KEY, usn TEXT UNIQUE, name TEXT, roll_no INTEGER, class_id INTEGER, voice_enrolled INTEGER DEFAULT 0)''')
        cur.execute('''CREATE TABLE attendance (id INTEGER PRIMARY KEY, student_id INTEGER, class_id INTEGER, date TEXT, status TEXT, similarity REAL)''')
        # create default admin
        hashed = pwd_ctx.hash('admin123')
        cur.execute('INSERT INTO admins (username,password) VALUES (?,?)', ('admin', hashed))
        conn.commit()
        conn.close()

init_db()

# --- Auth helpers ---
def get_admin_by_username(username):
    conn = get_conn(); cur = conn.cursor(); cur.execute('SELECT * FROM admins WHERE username=?',(username,)); r=cur.fetchone(); conn.close(); return r

def verify_password(plain, hashed):
    return pwd_ctx.verify(plain, hashed)

# --- Routes ---
@app.get('/')
def root():
    return RedirectResponse('/admin/login')

@app.get('/admin/login')
def login_get(request: Request):
    return templates.TemplateResponse('login.html', {'request': request, 'msg':''})

@app.post('/admin/login')
def login_post(request: Request, username: str = Form(...), password: str = Form(...)):
    admin = get_admin_by_username(username)
    if not admin or (not verify_password(password, admin['password'])):
        return templates.TemplateResponse('login.html', {'request': request, 'msg':'Invalid credentials'})
    resp = RedirectResponse('/admin/dashboard', status_code=302)
    # simple session via cookie (not secure for production)
    resp.set_cookie('admin_user', username)
    return resp

def require_login(request: Request):
    user = request.cookies.get('admin_user')
    if not user:
        raise HTTPException(status_code=401, detail='Login required')
    return user

@app.get('/admin/logout')
def logout():
    resp = RedirectResponse('/admin/login')
    resp.delete_cookie('admin_user')
    return resp

@app.get('/admin/dashboard')
def dashboard(request: Request):
    user = require_login(request)
    conn = get_conn(); cur = conn.cursor(); cur.execute('SELECT * FROM classes'); classes = cur.fetchall(); conn.close()
    return templates.TemplateResponse('dashboard.html', {'request': request, 'user': user, 'classes': classes})

# Classes
@app.post('/admin/classes/add')
def add_class(request: Request, class_code: str = Form(...), class_name: str = Form(...)):
    user = require_login(request)
    conn = get_conn(); cur = conn.cursor(); cur.execute('INSERT INTO classes (class_code,class_name) VALUES (?,?)',(class_code,class_name)); conn.commit(); conn.close()
    return RedirectResponse('/admin/dashboard', status_code=302)

@app.get('/admin/class/{class_id}')
def class_view(request: Request, class_id: int):
    user = require_login(request)
    conn = get_conn(); cur = conn.cursor(); cur.execute('SELECT * FROM classes WHERE id=?',(class_id,)); cls = cur.fetchone()
    cur.execute('SELECT * FROM students WHERE class_id=? ORDER BY roll_no',(class_id,)); students = cur.fetchall(); conn.close()
    return templates.TemplateResponse('class.html', {'request': request, 'class': cls, 'students': students})

# Students
@app.post('/admin/class/{class_id}/students/add')
def add_student(request: Request, class_id: int, usn: str = Form(...), name: str = Form(...), roll_no: int = Form(...)):
    user = require_login(request)
    conn = get_conn(); cur = conn.cursor(); cur.execute('INSERT INTO students (usn,name,roll_no,class_id) VALUES (?,?,?,?)',(usn,name,roll_no,class_id)); conn.commit(); conn.close()
    return RedirectResponse(f'/admin/class/{class_id}', status_code=302)

@app.post('/admin/class/{class_id}/students/delete')
def delete_student(request: Request, class_id: int, student_id: int = Form(...)):
    user = require_login(request)
    conn = get_conn(); cur = conn.cursor(); cur.execute('DELETE FROM students WHERE id=?',(student_id,)); conn.commit(); conn.close()
    return RedirectResponse(f'/admin/class/{class_id}', status_code=302)

# Attendance take (calls voice verification API)
@app.post('/admin/class/{class_id}/take_attendance')
def take_attendance(request: Request, class_id: int, student_usn: str = Form(...)):
    user = require_login(request)
    # Call voice verification endpoint
    # Expect frontend to record audio blob and POST to /admin/class/{class_id}/take_attendance with audio file as 'file' and student_usn
    # For simplicity, this endpoint expects multipart form with file
    return {'ok': True, 'message': 'Use /api/verify endpoint from front-end to verify and then call mark endpoint to save attendance.'}

# API endpoints for frontend to call
@app.get('/admin/attendance/{class_id}')
def view_attendance(request: Request, class_id: int, date: Optional[str] = None):
    user = require_login(request)
    conn = get_conn(); cur = conn.cursor();
    if not date:
        date = datetime.date.today().isoformat()
    cur.execute('''SELECT a.id,a.student_id,a.date,a.status,a.similarity,s.usn,s.name,s.roll_no FROM attendance a JOIN students s ON a.student_id=s.id WHERE a.class_id=? AND a.date=?''',(class_id,date))
    rows = cur.fetchall(); conn.close()
    return templates.TemplateResponse('attendance.html', {'request': request, 'rows': rows, 'class_id': class_id, 'date': date})

@app.get('/admin/attendance/export/{class_id}')
def export_attendance(class_id: int, date: Optional[str] = None):
    if not date:
        date = datetime.date.today().isoformat()
    conn = get_conn(); cur = conn.cursor(); cur.execute('''SELECT a.date,s.usn,s.name,s.roll_no,a.status,a.similarity FROM attendance a JOIN students s ON a.student_id=s.id WHERE a.class_id=? AND a.date=?''',(class_id,date))
    rows = cur.fetchall(); conn.close()
    output = io.StringIO(); writer = csv.writer(output); writer.writerow(['date','usn','name','roll','status','similarity'])
    for r in rows:
        writer.writerow(r)
    output.seek(0)
    return HTMLResponse(content=output.getvalue(), status_code=200, media_type='text/csv')

# Simple health
@app.get('/health')
def health():
    return {'status':'ok'}
