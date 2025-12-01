# SmartVoiceAttendance - Admin Panel

This is a minimal Admin Panel built with FastAPI + Jinja2 + SQLite.

## Features
- Admin login (single admin created on first run)
- Create / Manage Classes
- Add / Edit / Delete Students
- Take attendance for a class (this triggers the existing verification API)
- View attendance records and export CSV

## Quick run (local)
1. Install deps:

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

2. Run:

```bash
uvicorn main:app --reload --port 10000
```

3. Open http://localhost:10000/admin/login

Default admin will be created if database empty:
- username: admin
- password: admin123

## Notes
Update `VOICE_API_BASE` in `main.py` to point to your deployed voice verifier service (e.g., https://smartattendancesystem-6ybk.onrender.com)
