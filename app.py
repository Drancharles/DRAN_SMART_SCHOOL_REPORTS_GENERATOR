import os
import secrets
import hashlib
import sqlite3
from functools import wraps
from datetime import datetime
from jinja2 import ChoiceLoader, DictLoader
from flask import (Flask, render_template, request, redirect, url_for, session,
                   flash, abort, make_response)
from werkzeug.security import generate_password_hash, check_password_hash

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DATABASE", os.path.join(APP_DIR, "busagwa_reports.db"))

os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

def get_secret_key():
    key = os.environ.get("SECRET_KEY")
    if key:
        return key
    # Fallback: generate once and keep it on disk so all workers share it.
    key_file = os.path.join(os.path.dirname(DB_PATH), ".secret_key")
    try:
        with open(key_file) as f:
            return f.read().strip()
    except OSError:
        key = secrets.token_hex(32)
        try:
            with open(key_file, "w") as f:
                f.write(key)
        except OSError:
            pass
        return key

APP_VERSION = "2026-11-28-e"

CONTACTS = [
    {"display": "+256 740 737 550", "tel": "+256740737550"},
    {"display": "+256 756 222 160", "tel": "+256756222160"},
]

app = Flask(__name__)
app.secret_key = get_secret_key()
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024  # upload safety limit
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=bool(os.environ.get("RENDER")))

# ---- Built-in pages (kept inside this file, no extra template files needed) ----
INLINE_TEMPLATES = {
    "public_base.html": """
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{% block title %}BUSAGWA Report Cards{% endblock %}</title>
<style>
  *{box-sizing:border-box}
  body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#f3f6fb;color:#1c2733}
  header{background:#12355b;color:#fff;padding:14px 20px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px}
  header a{color:#fff;text-decoration:none;margin-left:14px;font-size:15px}
  header .brand{font-weight:700;font-size:18px;margin:0}
  main{max-width:520px;margin:24px auto;padding:0 16px}
  .card{background:#fff;border-radius:12px;padding:22px;box-shadow:0 2px 10px rgba(0,0,0,.08)}
  h1{margin:0 0 6px;font-size:22px}
  p.sub{margin:0 0 16px;color:#5b6b7b}
  label{display:block;margin:12px 0 4px;font-weight:600;font-size:14px}
  input,textarea{width:100%;padding:11px;border:1px solid #c5d0dc;border-radius:8px;font-size:16px}
  button,.btn{display:inline-block;width:100%;margin-top:18px;padding:12px;background:#1b6ec2;color:#fff;border:0;border-radius:8px;font-size:16px;font-weight:600;text-align:center;text-decoration:none;cursor:pointer}
  .btn.alt{background:#25a244}
  .msg{padding:10px 12px;border-radius:8px;margin-bottom:10px;font-size:14px}
  .msg.error{background:#fde8e8;color:#9b1c1c}
  .msg.success{background:#e3f7e8;color:#176b2c}
  .code{font-size:28px;letter-spacing:2px;font-weight:800;text-align:center;background:#eef4fb;border:2px dashed #1b6ec2;border-radius:10px;padding:16px;margin:16px 0}
  footer{text-align:center;padding:20px 16px;color:#5b6b7b;font-size:14px}
  footer a{color:#1b6ec2;text-decoration:none}
  .small{font-size:14px;color:#5b6b7b;margin-top:14px;text-align:center}
</style>
</head>
<body>
<header>
  <p class="brand">BUSAGWA Report Cards</p>
  <nav>
    <a href="{{ url_for('home') }}">Home</a>
    <a href="{{ url_for('school_signup') }}">Sign up</a>
    <a href="{{ url_for('school_login') }}">Login</a>
    <a href="{{ url_for('contact') }}">Contact</a>
  </nav>
</header>
<main>
  {% with messages = get_flashed_messages(with_categories=true) %}
    {% for category, message in messages %}
      <div class="msg {{ category }}">{{ message }}</div>
    {% endfor %}
  {% endwith %}
  {% block content %}{% endblock %}
</main>
<footer>
  Contact us:
  {% for c in contacts %}
    <a href="tel:{{ c.tel }}">{{ c.display }}</a>
    {% if not loop.last %} &middot; {% endif %}
  {% endfor %}
</footer>
</body>
</html>
""",
    "school_signup.html": """
{% extends "public_base.html" %}
{% block title %}School Sign Up{% endblock %}
{% block content %}
<div class="card">
  <h1>Register your school</h1>
  <p class="sub">Create an account to manage students, marks and report cards.</p>
  <form method="post" autocomplete="off">
    <label>School name *</label>
    <input name="name" required value="{{ form.get('name','') }}">
    <label>Motto</label>
    <input name="motto" value="{{ form.get('motto','') }}">
    <label>Address</label>
    <input name="address" value="{{ form.get('address','') }}">
    <label>School phone</label>
    <input name="phone" type="tel" value="{{ form.get('phone','') }}">
    <label>School email</label>
    <input name="email" type="email" value="{{ form.get('email','') }}">
    <label>Choose a username *</label>
    <input name="username" required minlength="3" value="{{ form.get('username','') }}">
    <label>Password * (at least 8 characters)</label>
    <input name="password" type="password" required minlength="8">
    <label>Confirm password *</label>
    <input name="confirm_password" type="password" required minlength="8">
    <button type="submit">Create school account</button>
  </form>
  <p class="small">Already registered? <a href="{{ url_for('school_login') }}">Log in</a></p>
</div>
{% endblock %}
""",
    "school_welcome.html": """
{% extends "public_base.html" %}
{% block title %}Account created{% endblock %}
{% block content %}
<div class="card">
  <h1>Account created</h1>
  <p class="sub">Your school is registered. Save this access code. You need it, with your username and password, every time you log in.</p>
  <div class="code">{{ code }}</div>
  <p class="small">Take a screenshot or write it down. It is shown only once. If you lose it, call {{ contacts[0].display }}.</p>
  <a class="btn" href="{{ url_for('school_dashboard') }}">Continue to my dashboard</a>
</div>
{% endblock %}
""",
    "contact.html": """
{% extends "public_base.html" %}
{% block title %}Contact{% endblock %}
{% block content %}
<div class="card">
  <h1>Contact us</h1>
  <p class="sub">Need help with sign up, login or report cards? Reach us on:</p>
  {% for c in contacts %}
    <a class="btn" href="tel:{{ c.tel }}">Call {{ c.display }}</a>
  {% endfor %}
</div>
{% endblock %}
""",
}
app.jinja_loader = ChoiceLoader([DictLoader(INLINE_TEMPLATES), app.jinja_loader])

# Adds "Sign up" + contact links to your existing home and school login pages
# without editing their HTML files.
@app.after_request
def add_public_links(resp):
    if (request.endpoint in ("home", "school_login") and resp.status_code == 200
            and resp.mimetype == "text/html"):
        body = resp.get_data(as_text=True)
        if "/school/signup" not in body and "</body>" in body:
            links = (
                '<div style="max-width:520px;margin:18px auto;padding:14px;text-align:center;'
                'font-family:system-ui,sans-serif;font-size:15px">'
                '<a href="' + url_for("school_signup") + '" style="display:inline-block;'
                'background:#1b6ec2;color:#fff;padding:10px 18px;border-radius:8px;'
                'text-decoration:none;font-weight:600">Sign up your school</a>'
                '<p style="margin:12px 0 0;color:#5b6b7b">Help: '
                + " &middot; ".join(
                    '<a href="tel:%s">%s</a>'
                    % (c["tel"], c["display"]) for c in CONTACTS)
                + '</p></div>'
            )
            body = body[::-1].replace(">ydob/<", (links + "</body>")[::-1], 1)[::-1]
            resp.set_data(body)
    return resp

# Demonstration bands only. Schools must confirm and configure applicable official rules.
DEFAULT_BANDS = [
    (80, "A", "Exceptional"), (70, "B", "Outstanding"),
    (60, "C", "Satisfactory"), (50, "D", "Basic"), (0, "E", "Elementary")
]


LEVELS = ["Pre-Primary", "Nursery", "Primary", "Lower Secondary", "Upper Secondary"]
TERMS = ["Term 1", "Term 2", "Term 3"]
MAX_IMAGE_BYTES = 2 * 1024 * 1024

CLASSES = {
    "Pre-Primary": ["PP1", "PP2", "PP3"],
    "Nursery": ["Baby Class", "Middle Class", "Top Class"],
    "Primary": ["P.1", "P.2", "P.3", "P.4", "P.5", "P.6", "P.7"],
    "Lower Secondary": ["S.1", "S.2", "S.3", "S.4"],
    "Upper Secondary": ["S.5", "S.6"],
}

_ECD = [
    ("Learning areas", [
        "Language Development", "Reading", "Writing", "Numbers (Numeracy)",
        "Social Development", "Health Habits", "Environmental Studies",
        "Religious Education", "Creative Arts", "Music, Dance and Drama",
        "Physical Education", "Local Language", "English",
    ]),
]

# Subject suggestions by level (schools can also type their own subject).
SUBJECTS = {
    "Pre-Primary": _ECD,
    "Nursery": _ECD,
    "Primary": [
        ("Core subjects", [
            "English", "Mathematics", "Science", "Social Studies",
            "Religious Education (CRE)", "Religious Education (IRE)",
        ]),
        ("Lower primary (P.1 - P.3)", [
            "Literacy", "Numeracy", "Local Language", "Reading", "Writing",
            "Health Habits", "Creative Arts and Physical Education",
        ]),
        ("Other subjects", [
            "Kiswahili", "Creative Arts", "Physical Education",
            "Music, Dance and Drama", "Computer Studies / ICT", "Agriculture",
        ]),
    ],
    "Lower Secondary": [
        ("Compulsory", [
            "English Language", "Mathematics", "Physics", "Chemistry", "Biology",
            "Geography", "History and Political Education",
            "Christian Religious Education", "Islamic Religious Education",
            "Kiswahili", "Physical Education", "Entrepreneurship Education",
            "Computer Studies / ICT",
        ]),
        ("Electives", [
            "Agriculture", "Art and Design", "Performing Arts (Music, Dance and Drama)",
            "Technology and Design", "Nutrition and Food Technology",
            "Literature in English", "Luganda", "Commerce", "Principles of Accounts",
            "Technical Drawing", "French", "German", "Arabic", "Latin", "Chinese",
        ]),
    ],
    "Upper Secondary": [
        ("Principal - Sciences", [
            "Physics", "Chemistry", "Biology", "Mathematics", "Agriculture",
            "Technical Drawing", "Nutrition and Food Technology",
        ]),
        ("Principal - Arts and Languages", [
            "Divinity (CRE)", "Islamic Religious Education", "History", "Geography",
            "Economics", "Entrepreneurship Education", "Literature in English",
            "Kiswahili", "Luganda", "Fine Art", "Music", "Arabic", "French",
            "German", "Latin", "Chinese",
        ]),
        ("Subsidiary", ["General Paper", "Subsidiary ICT", "Subsidiary Mathematics"]),
    ],
}

# Columns without the big image blobs, so list pages stay fast.
STUDENT_COLS = ("id, school_id, admission_no, full_name, gender, level, class_name, stream, "
                "date_of_birth, (photo IS NOT NULL) AS has_photo")
SCHOOL_COLS = ("id, name, motto, address, phone, email, logo_url, access_code, username, active, "
               "created_at, watermark_mode, watermark_text, (badge IS NOT NULL) AS has_badge")

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con

def init_db():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS admins (
      id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS schools (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL, motto TEXT DEFAULT '', address TEXT DEFAULT '',
      phone TEXT DEFAULT '', email TEXT DEFAULT '', logo_url TEXT DEFAULT '',
      access_code TEXT UNIQUE NOT NULL, username TEXT NOT NULL,
      password_hash TEXT NOT NULL, active INTEGER DEFAULT 1,
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS students (
      id INTEGER PRIMARY KEY AUTOINCREMENT, school_id INTEGER NOT NULL,
      admission_no TEXT NOT NULL, full_name TEXT NOT NULL, gender TEXT DEFAULT '',
      level TEXT NOT NULL, class_name TEXT NOT NULL, stream TEXT DEFAULT '',
      date_of_birth TEXT DEFAULT '',
      UNIQUE(school_id, admission_no),
      FOREIGN KEY(school_id) REFERENCES schools(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS marks (
      id INTEGER PRIMARY KEY AUTOINCREMENT, school_id INTEGER NOT NULL,
      student_id INTEGER NOT NULL, academic_year TEXT NOT NULL,
      term TEXT NOT NULL, subject TEXT NOT NULL, score REAL NOT NULL,
      max_score REAL NOT NULL DEFAULT 100, teacher_comment TEXT DEFAULT '',
      UNIQUE(student_id, academic_year, term, subject),
      FOREIGN KEY(school_id) REFERENCES schools(id) ON DELETE CASCADE,
      FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS grade_bands (
      id INTEGER PRIMARY KEY AUTOINCREMENT, school_id INTEGER NOT NULL,
      level TEXT NOT NULL, min_percent REAL NOT NULL, grade TEXT NOT NULL,
      descriptor TEXT NOT NULL,
      FOREIGN KEY(school_id) REFERENCES schools(id) ON DELETE CASCADE
    );
    """)
    for table, definition in [
        ("students", "photo BLOB"), ("students", "photo_mime TEXT DEFAULT ''"),
        ("schools", "badge BLOB"), ("schools", "badge_mime TEXT DEFAULT ''"),
        ("schools", "watermark_mode TEXT DEFAULT 'none'"),
        ("schools", "watermark_text TEXT DEFAULT ''"),
    ]:
        column = definition.split()[0]
        existing_cols = [r["name"] for r in con.execute("PRAGMA table_info(%s)" % table)]
        if column not in existing_cols:
            con.execute("ALTER TABLE %s ADD COLUMN %s" % (table, definition))
    con.execute("""CREATE TABLE IF NOT EXISTS school_subjects (
      id INTEGER PRIMARY KEY AUTOINCREMENT, school_id INTEGER NOT NULL,
      level TEXT NOT NULL, class_name TEXT NOT NULL DEFAULT '', subject TEXT NOT NULL,
      UNIQUE(school_id, level, class_name, subject),
      FOREIGN KEY(school_id) REFERENCES schools(id) ON DELETE CASCADE
    )""")
    username = os.environ.get("ADMIN_USERNAME", "busagwa")
    password = os.environ.get("ADMIN_PASSWORD", "112233")
    existing = con.execute("SELECT id FROM admins WHERE username=?", (username,)).fetchone()
    if not existing:
        con.execute("INSERT INTO admins(username,password_hash) VALUES(?,?)",
                    (username, generate_password_hash(password)))
    elif os.environ.get("ADMIN_PASSWORD"):
        # Keep the admin password in sync with the Render environment variable.
        con.execute("UPDATE admins SET password_hash=? WHERE id=?",
                    (generate_password_hash(password), existing["id"]))
    con.commit()
    con.close()

init_db()  # runs under gunicorn too, not just `python app.py`

@app.context_processor
def inject_contacts():
    # Available in every template as {{ contacts }}
    return {"contacts": CONTACTS, "app_version": APP_VERSION}

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin_id"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper

def school_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("school_id"):
            return redirect(url_for("school_login"))
        con = db()
        school = con.execute("SELECT id FROM schools WHERE id=? AND active=1",
                             (session["school_id"],)).fetchone()
        con.close()
        if not school:
            session.clear()
            flash("This school account is inactive. Contact the platform administrator.", "error")
            return redirect(url_for("school_login"))
        return fn(*args, **kwargs)
    return wrapper

def current_school():
    con = db()
    school = con.execute("SELECT %s FROM schools WHERE id=?" % SCHOOL_COLS, (session.get("school_id"),)).fetchone()
    con.close()
    return school

def grade_for(school_id, level, percent):
    con = db()
    bands = con.execute("""SELECT min_percent, grade, descriptor FROM grade_bands
                           WHERE school_id=? AND level=? ORDER BY min_percent DESC""",
                        (school_id, level)).fetchall()
    con.close()
    if not bands:
        bands = DEFAULT_BANDS
    for minimum, grade, descriptor in bands:
        if percent >= minimum:
            return grade, descriptor
    return "E", "Elementary"

@app.route("/")
def home():
    if session.get("admin_id"):
        return redirect(url_for("admin_dashboard"))
    if session.get("school_id"):
        return redirect(url_for("school_dashboard"))
    return render_template("home.html")

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        con = db()
        user = con.execute("SELECT * FROM admins WHERE username=?", (request.form.get("username","").strip(),)).fetchone()
        con.close()
        if user and check_password_hash(user["password_hash"], request.form.get("password","")):
            session.clear()
            session["admin_id"] = user["id"]
            return redirect(url_for("admin_dashboard"))
        flash("Invalid administrator username or password.", "error")
    return render_template("admin_login.html")

@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/admin")
@admin_required
def admin_dashboard():
    con = db()
    schools = con.execute("SELECT %s FROM schools ORDER BY created_at DESC" % SCHOOL_COLS).fetchall()
    counts = {
        "schools": con.execute("SELECT COUNT(*) FROM schools").fetchone()[0],
        "active": con.execute("SELECT COUNT(*) FROM schools WHERE active=1").fetchone()[0],
        "students": con.execute("SELECT COUNT(*) FROM students").fetchone()[0]
    }
    con.close()
    return render_template("admin_dashboard.html", schools=schools, counts=counts)

@app.route("/admin/schools/new", methods=["GET", "POST"])
@admin_required
def create_school():
    if request.method == "POST":
        name = request.form.get("name","").strip()
        username = request.form.get("username","").strip()
        password = request.form.get("password","")
        if not name or not username or len(password) < 10:
            flash("Enter a school name, username and password of at least 10 characters.", "error")
            return render_template("school_new.html")
        code = "BUS-" + secrets.token_hex(4).upper()
        con = db()
        try:
            con.execute("""INSERT INTO schools(name,motto,address,phone,email,logo_url,access_code,
                           username,password_hash,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                        (name, request.form.get("motto","").strip(), request.form.get("address","").strip(),
                         request.form.get("phone","").strip(), request.form.get("email","").strip(),
                         request.form.get("logo_url","").strip(), code, username,
                         generate_password_hash(password), datetime.utcnow().isoformat()))
            con.commit()
        except sqlite3.IntegrityError:
            con.close()
            flash("That school username or access code already exists. Try again.", "error")
            return render_template("school_new.html")
        con.close()
        session["new_access_code"] = code
        return redirect(url_for("school_created"))
    return render_template("school_new.html")

@app.route("/admin/schools/created")
@admin_required
def school_created():
    code = session.pop("new_access_code", None)
    if not code:
        return redirect(url_for("admin_dashboard"))
    return render_template("school_created.html", code=code)

@app.route("/admin/schools/<int:school_id>/toggle", methods=["POST"])
@admin_required
def toggle_school(school_id):
    con = db()
    con.execute("UPDATE schools SET active=CASE active WHEN 1 THEN 0 ELSE 1 END WHERE id=?", (school_id,))
    con.commit()
    con.close()
    flash("School account status updated.", "success")
    return redirect(url_for("admin_dashboard"))

@app.route("/school/login", methods=["GET", "POST"])
def school_login():
    if request.method == "POST":
        code = request.form.get("access_code","").strip().upper()
        username = request.form.get("username","").strip()
        con = db()
        school = con.execute("SELECT id, active, password_hash FROM schools WHERE access_code=? AND username=?",
                             (code, username)).fetchone()
        con.close()
        if school and school["active"] and check_password_hash(school["password_hash"], request.form.get("password","")):
            session.clear()
            session["school_id"] = school["id"]
            return redirect(url_for("school_dashboard"))
        flash("Login failed. Check your access code, username and password, or call " + " / ".join(c["display"] for c in CONTACTS) + ".", "error")
    return render_template("school_login.html")


@app.route("/version")
def version():
    return "BUSAGWA report cards - version " + APP_VERSION, 200, {"Content-Type": "text/plain"}

@app.route("/contact")
def contact():
    return render_template("contact.html")

@app.route("/school/signup", methods=["GET", "POST"])
def school_signup():
    if request.method == "POST":
        f = request.form
        name = f.get("name", "").strip()
        username = f.get("username", "").strip()
        password = f.get("password", "")
        confirm = f.get("confirm_password", "")
        errors = []
        if not name:
            errors.append("Enter your school name.")
        if len(username) < 3 or " " in username:
            errors.append("Username must be at least 3 characters with no spaces.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters.")
        if password != confirm:
            errors.append("Passwords do not match.")
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("school_signup.html", form=f)

        con = db()
        school_id, code = None, None
        for _ in range(5):  # retry in the rare case of an access-code clash
            code = "BUS-" + secrets.token_hex(4).upper()
            try:
                cur = con.execute("""INSERT INTO schools(name,motto,address,phone,email,logo_url,
                                     access_code,username,password_hash,created_at)
                                     VALUES(?,?,?,?,?,?,?,?,?,?)""",
                                  (name, f.get("motto", "").strip(), f.get("address", "").strip(),
                                   f.get("phone", "").strip(), f.get("email", "").strip(), "",
                                   code, username, generate_password_hash(password),
                                   datetime.utcnow().isoformat()))
                con.commit()
                school_id = cur.lastrowid
                break
            except sqlite3.IntegrityError:
                con.rollback()
        con.close()
        if not school_id:
            flash("Could not create the account. Please try again.", "error")
            return render_template("school_signup.html", form=f)

        session.clear()
        session["school_id"] = school_id
        session["signup_access_code"] = code
        return redirect(url_for("school_welcome"))
    return render_template("school_signup.html", form={})

@app.route("/school/welcome")
@school_required
def school_welcome():
    code = session.pop("signup_access_code", None)
    if not code:
        return redirect(url_for("school_dashboard"))
    return render_template("school_welcome.html", code=code)

@app.route("/school/logout")
def school_logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/school")
@school_required
def school_dashboard():
    school = current_school()
    con = db()
    students = con.execute("SELECT COUNT(*) FROM students WHERE school_id=?", (school["id"],)).fetchone()[0]
    marks = con.execute("SELECT COUNT(*) FROM marks WHERE school_id=?", (school["id"],)).fetchone()[0]
    latest = con.execute("SELECT %s FROM students WHERE school_id=? ORDER BY full_name LIMIT 8" % STUDENT_COLS, (school["id"],)).fetchall()
    con.close()
    return render_template("school_dashboard.html", school=school, students=students, marks=marks, latest=latest)

# ---------------- Images: student photos and school badge (all optional) ----------------
def sniff_image(data):
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None

def read_image(field):
    """Returns (bytes, mime) or (None, None) when no file was chosen."""
    f = request.files.get(field)
    if not f or not f.filename:
        return None, None
    data = f.read()
    if not data:
        return None, None
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Image is too large. Please use one under 2 MB.")
    mime = sniff_image(data)
    if not mime:
        raise ValueError("Please upload a JPG, PNG or WEBP image.")
    return data, mime

def send_image(data, mime):
    resp = make_response(data)
    resp.headers["Content-Type"] = mime
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.set_etag(hashlib.md5(data).hexdigest())
    resp.cache_control.private = True
    resp.cache_control.no_cache = True
    return resp.make_conditional(request)

@app.errorhandler(413)
def file_too_large(e):
    flash("That file is too large. Please use an image under 2 MB.", "error")
    return redirect(request.referrer or url_for("home"))

@app.route("/school/badge")
@school_required
def school_badge():
    con = db()
    row = con.execute("SELECT badge, badge_mime FROM schools WHERE id=?", (session["school_id"],)).fetchone()
    con.close()
    if not row or not row["badge"]:
        abort(404)
    return send_image(row["badge"], row["badge_mime"] or "image/png")

@app.route("/school/student/<int:student_id>/photo")
@school_required
def student_photo(student_id):
    con = db()
    row = con.execute("SELECT photo, photo_mime FROM students WHERE id=? AND school_id=?",
                      (student_id, session["school_id"])).fetchone()
    con.close()
    if not row or not row["photo"]:
        abort(404)
    return send_image(row["photo"], row["photo_mime"] or "image/jpeg")

@app.route("/school/student/<int:student_id>/photo/update", methods=["POST"])
@school_required
def student_photo_update(student_id):
    con = db()
    owned = con.execute("SELECT id FROM students WHERE id=? AND school_id=?",
                        (student_id, session["school_id"])).fetchone()
    if not owned:
        con.close()
        abort(404)
    try:
        if request.form.get("remove"):
            con.execute("UPDATE students SET photo=NULL, photo_mime='' WHERE id=?", (student_id,))
            flash("Photo removed.", "success")
        else:
            photo, mime = read_image("photo")
            if not photo:
                raise ValueError("Choose a photo first.")
            con.execute("UPDATE students SET photo=?, photo_mime=? WHERE id=?", (photo, mime, student_id))
            flash("Photo saved.", "success")
        con.commit()
    except ValueError as e:
        flash(str(e), "error")
    con.close()
    return redirect(url_for("students_page"))

@app.route("/school/student/<int:student_id>/delete", methods=["POST"])
@school_required
def student_delete(student_id):
    con = db()
    con.execute("DELETE FROM students WHERE id=? AND school_id=?", (student_id, session["school_id"]))
    con.commit()
    con.close()
    flash("Student deleted.", "success")
    return redirect(url_for("students_page"))

# ---------------- School profile: badge + watermark ----------------
@app.route("/school/profile", methods=["GET", "POST"])
@school_required
def school_profile():
    school = current_school()
    if request.method == "POST":
        f = request.form
        con = db()
        try:
            name = f.get("name", "").strip()
            if not name:
                raise ValueError("School name is required.")
            badge, mime = read_image("badge")
            remove_badge = bool(f.get("remove_badge"))
            will_have_badge = bool(badge) or (bool(school["has_badge"]) and not remove_badge)
            mode = f.get("watermark_mode", "none")
            if mode not in ("none", "badge", "text"):
                mode = "none"
            if mode == "badge" and not will_have_badge and not f.get("logo_url", "").strip():
                mode = "none"
                flash("Upload a badge first to use it as a watermark.", "error")
            con.execute("""UPDATE schools SET name=?,motto=?,address=?,phone=?,email=?,logo_url=?,
                           watermark_mode=?,watermark_text=? WHERE id=?""",
                        (name, f.get("motto", "").strip(), f.get("address", "").strip(),
                         f.get("phone", "").strip(), f.get("email", "").strip(),
                         f.get("logo_url", "").strip(), mode, f.get("watermark_text", "").strip(),
                         school["id"]))
            if badge:
                con.execute("UPDATE schools SET badge=?, badge_mime=? WHERE id=?", (badge, mime, school["id"]))
            elif remove_badge:
                con.execute("UPDATE schools SET badge=NULL, badge_mime='' WHERE id=?", (school["id"],))
            con.commit()
            flash("School profile updated.", "success")
        except ValueError as e:
            flash(str(e), "error")
        con.close()
        return redirect(url_for("school_profile"))
    return render_template("school_profile.html", school=school)

# ---------------- Students ----------------
@app.route("/school/students", methods=["GET", "POST"])
@school_required
def students_page():
    school = current_school()
    con = db()
    if request.method == "POST":
        f = request.form
        try:
            level = f.get("level", "")
            if level not in LEVELS:
                raise ValueError("Choose a valid level.")
            if not (f.get("admission_no", "").strip() and f.get("full_name", "").strip()
                    and f.get("class_name", "").strip()):
                raise ValueError("Admission number, full name and class are required.")
            photo, mime = read_image("photo")  # optional
            con.execute("""INSERT INTO students(school_id,admission_no,full_name,gender,level,class_name,
                           stream,date_of_birth,photo,photo_mime) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                        (school["id"], f.get("admission_no", "").strip(), f.get("full_name", "").strip(),
                         f.get("gender", ""), level, f.get("class_name", "").strip(),
                         f.get("stream", "").strip(), f.get("date_of_birth", ""), photo, mime or ""))
            con.commit()
            flash("Student added successfully.", "success")
        except ValueError as e:
            flash(str(e), "error")
        except sqlite3.IntegrityError:
            flash("Admission number already exists in this school.", "error")
        con.close()
        return redirect(url_for("students_page"))
    rows = con.execute("SELECT %s FROM students WHERE school_id=? ORDER BY level,class_name,full_name" % STUDENT_COLS,
                       (school["id"],)).fetchall()
    con.close()
    return render_template("students.html", school=school, students=rows, levels=LEVELS, classes=CLASSES)

# ---------------- Marks (subjects depend on the student's level) ----------------
@app.route("/school/marks", methods=["GET", "POST"])
@school_required
def marks_page():
    school = current_school()
    con = db()
    if request.method == "POST":
        f = request.form
        try:
            student_id = int(f.get("student_id"))
            student = con.execute("SELECT id FROM students WHERE id=? AND school_id=?",
                                  (student_id, school["id"])).fetchone()
            score = float(f.get("score"))
            maximum = float(f.get("max_score") or 100)
            selected = f.get("subject_select", "")
            subject = f.get("subject_custom", "").strip() if selected == "__other" else selected.strip()
            subject = subject or f.get("subject", "").strip()
            year = f.get("academic_year", "").strip()
            term = f.get("term", "").strip()
            if not student or not subject or not year or not term or maximum <= 0 or score < 0 or score > maximum:
                raise ValueError()
            con.execute("""INSERT INTO marks(school_id,student_id,academic_year,term,subject,score,max_score,teacher_comment)
                           VALUES(?,?,?,?,?,?,?,?)
                           ON CONFLICT(student_id,academic_year,term,subject) DO UPDATE SET
                           score=excluded.score,max_score=excluded.max_score,teacher_comment=excluded.teacher_comment""",
                        (school["id"], student_id, year, term, subject, score, maximum,
                         f.get("teacher_comment", "").strip()))
            con.commit()
            flash("Assessment saved.", "success")
        except (ValueError, TypeError):
            flash("Check the student, subject, score and maximum score.", "error")
        con.close()
        return redirect(url_for("marks_page"))
    students = con.execute("SELECT %s FROM students WHERE school_id=? ORDER BY class_name,full_name" % STUDENT_COLS,
                           (school["id"],)).fetchall()
    rows = con.execute("""SELECT m.*,s.full_name,s.admission_no FROM marks m
                          JOIN students s ON s.id=m.student_id
                          WHERE m.school_id=? ORDER BY m.id DESC LIMIT 50""", (school["id"],)).fetchall()
    con.close()
    students_data = [{"id": s["id"], "name": s["full_name"], "adm": s["admission_no"],
                      "level": s["level"], "cls": s["class_name"]} for s in students]
    return render_template("marks.html", school=school, students=students, students_data=students_data,
                           levels=LEVELS, marks=rows, subjects=SUBJECTS, terms=TERMS,
                           extra=extra_subjects(school["id"]), year=datetime.now().year)

UPSERT_MARK = """INSERT INTO marks(school_id,student_id,academic_year,term,subject,score,max_score,teacher_comment)
                 VALUES(?,?,?,?,?,?,?,?)
                 ON CONFLICT(student_id,academic_year,term,subject) DO UPDATE SET
                 score=excluded.score,max_score=excluded.max_score,teacher_comment=excluded.teacher_comment"""

@app.route("/school/marks/class", methods=["GET", "POST"])
@school_required
def marks_class():
    """Pick level -> class -> subject, then enter marks for every learner on one sheet."""
    school = current_school()
    f = request.form if request.method == "POST" else request.args
    level = f.get("level", "")
    cls = f.get("cls", "")
    year = (f.get("academic_year") or str(datetime.now().year)).strip()
    term = f.get("term", TERMS[0])
    selected = f.get("subject_select", "")
    custom = f.get("subject_custom", "").strip()
    subject = custom if selected == "__other" else selected.strip()
    try:
        maximum = float(f.get("max_score") or 100)
        if maximum <= 0:
            maximum = 100.0
    except ValueError:
        maximum = 100.0
    con = db()
    pairs = [{"level": r["level"], "cls": r["class_name"]} for r in con.execute(
        "SELECT DISTINCT level, class_name FROM students WHERE school_id=? ORDER BY level,class_name",
        (school["id"],)).fetchall()]
    students = []
    if level and cls:
        students = con.execute("SELECT %s FROM students WHERE school_id=? AND level=? AND class_name=? ORDER BY full_name" % STUDENT_COLS,
                               (school["id"], level, cls)).fetchall()
    keep = dict(level=level, cls=cls, academic_year=year, term=term, subject_select=selected,
                subject_custom=custom, max_score=("%g" % maximum))
    if request.method == "POST":
        if not (students and subject and year and term):
            flash("Choose the level, class and subject first.", "error")
        else:
            saved = bad = 0
            for s in students:
                raw = f.get("score_%d" % s["id"], "").strip()
                if raw == "":
                    continue
                try:
                    score = float(raw)
                    if score < 0 or score > maximum:
                        raise ValueError()
                except ValueError:
                    bad += 1
                    continue
                con.execute(UPSERT_MARK, (school["id"], s["id"], year, term, subject, score, maximum,
                                          f.get("comment_%d" % s["id"], "").strip()))
                saved += 1
            con.commit()
            if saved:
                flash("Saved marks for %d learner(s)." % saved, "success")
            if bad:
                flash("%d score(s) were skipped (must be between 0 and %g)." % (bad, maximum), "error")
            if not saved and not bad:
                flash("Enter at least one score.", "error")
        con.close()
        return redirect(url_for("marks_class", **keep))
    existing = {}
    if students and subject:
        for r in con.execute("""SELECT student_id, score, teacher_comment FROM marks
                                WHERE school_id=? AND academic_year=? AND term=? AND subject=?""",
                             (school["id"], year, term, subject)).fetchall():
            existing[r["student_id"]] = {"score": r["score"], "comment": r["teacher_comment"]}
    con.close()
    sel = {"level": level, "cls": cls, "subject_select": selected, "subject_custom": custom, "subject": subject}
    return render_template("marks_class.html", school=school, levels=LEVELS, pairs=pairs, subjects=SUBJECTS,
                           terms=TERMS, students=students, existing=existing, sel=sel, keep=keep,
                           extra=extra_subjects(school["id"]),
                           year=year, term=term, maximum=maximum, subject=subject,
                           show_sheet=bool(students and subject), asked=bool(level and cls))


# ---------------- Subjects per level / class (schools add their own) ----------------
def extra_subjects(school_id):
    """{level: {class_name or '': [subject, ...]}} - subjects the school added itself."""
    con = db()
    rows = con.execute("SELECT level, class_name, subject FROM school_subjects WHERE school_id=? ORDER BY subject",
                       (school_id,)).fetchall()
    con.close()
    out = {}
    for r in rows:
        out.setdefault(r["level"], {}).setdefault(r["class_name"], []).append(r["subject"])
    return out

@app.route("/school/subjects", methods=["GET", "POST"])
@school_required
def subjects_page():
    school = current_school()
    con = db()
    if request.method == "POST":
        level = request.form.get("level", "")
        cls = request.form.get("cls", "").strip()[:40]
        names, seen = [], set()
        for part in request.form.get("names", "").replace(",", "\n").replace(";", "\n").splitlines():
            n = " ".join(part.split())[:60]
            if n and n.lower() not in seen:
                seen.add(n.lower())
                names.append(n)
        if level not in LEVELS or not names:
            flash("Choose a level and type at least one subject.", "error")
        else:
            added = 0
            for n in names:
                cur = con.execute("""INSERT OR IGNORE INTO school_subjects(school_id,level,class_name,subject)
                                     VALUES(?,?,?,?)""", (school["id"], level, cls, n))
                added += cur.rowcount
            con.commit()
            where = "%s - %s" % (level, cls) if cls else "%s (all classes)" % level
            flash("Added %d subject(s) to %s." % (added, where), "success")
        con.close()
        return redirect(url_for("subjects_page"))
    rows = con.execute("SELECT id, level, class_name, subject FROM school_subjects WHERE school_id=? ORDER BY class_name, subject",
                       (school["id"],)).fetchall()
    class_rows = con.execute("SELECT DISTINCT level, class_name FROM students WHERE school_id=?", (school["id"],)).fetchall()
    con.close()
    added = {}
    for r in rows:
        added.setdefault(r["level"], []).append(r)
    defaults = {lv: [n for _g, items in SUBJECTS.get(lv, []) for n in items] for lv in LEVELS}
    classes = {lv: list(CLASSES.get(lv, [])) for lv in LEVELS}
    for r in class_rows:
        if r["level"] in classes and r["class_name"] not in classes[r["level"]]:
            classes[r["level"]].append(r["class_name"])
    return render_template("subjects.html", school=school, levels=LEVELS, added=added,
                           defaults=defaults, classes=classes)

@app.route("/school/subjects/<int:subject_id>/delete", methods=["POST"])
@school_required
def subject_delete(subject_id):
    con = db()
    con.execute("DELETE FROM school_subjects WHERE id=? AND school_id=?", (subject_id, session["school_id"]))
    con.commit()
    con.close()
    flash("Subject removed.", "success")
    return redirect(url_for("subjects_page"))

# ---------------- Reports ----------------
# ---------------- Edit students ----------------
@app.route("/school/student/<int:student_id>/edit", methods=["GET", "POST"])
@school_required
def student_edit(student_id):
    school = current_school()
    con = db()
    student = con.execute("SELECT %s FROM students WHERE id=? AND school_id=?" % STUDENT_COLS,
                          (student_id, school["id"])).fetchone()
    if not student:
        con.close()
        abort(404)
    if request.method == "POST":
        f = request.form
        try:
            level = f.get("level", "")
            if level not in LEVELS:
                raise ValueError("Choose a valid level.")
            if not (f.get("admission_no", "").strip() and f.get("full_name", "").strip()
                    and f.get("class_name", "").strip()):
                raise ValueError("Admission number, full name and class are required.")
            con.execute("""UPDATE students SET admission_no=?,full_name=?,gender=?,level=?,class_name=?,
                           stream=?,date_of_birth=? WHERE id=? AND school_id=?""",
                        (f.get("admission_no", "").strip(), f.get("full_name", "").strip(),
                         f.get("gender", ""), level, f.get("class_name", "").strip(),
                         f.get("stream", "").strip(), f.get("date_of_birth", ""),
                         student_id, school["id"]))
            if f.get("remove_photo"):
                con.execute("UPDATE students SET photo=NULL, photo_mime='' WHERE id=?", (student_id,))
            else:
                photo, mime = read_image("photo")  # optional
                if photo:
                    con.execute("UPDATE students SET photo=?, photo_mime=? WHERE id=?",
                                (photo, mime, student_id))
            con.commit()
            con.close()
            flash("Student updated.", "success")
            return redirect(url_for("students_page"))
        except ValueError as e:
            flash(str(e), "error")
        except sqlite3.IntegrityError:
            flash("That admission number is already used by another student.", "error")
        con.close()
        return redirect(url_for("student_edit", student_id=student_id))
    con.close()
    return render_template("student_edit.html", school=school, student=student,
                           levels=LEVELS, classes=CLASSES)

# ---------------- Edit / delete marks ----------------
@app.route("/school/marks/<int:mark_id>/edit", methods=["GET", "POST"])
@school_required
def mark_edit(mark_id):
    school = current_school()
    con = db()
    mark = con.execute("""SELECT m.*, s.full_name, s.admission_no FROM marks m
                          JOIN students s ON s.id=m.student_id
                          WHERE m.id=? AND m.school_id=?""", (mark_id, school["id"])).fetchone()
    if not mark:
        con.close()
        abort(404)
    if request.method == "POST":
        try:
            score = float(request.form.get("score"))
            maximum = float(request.form.get("max_score") or 100)
            if maximum <= 0 or score < 0 or score > maximum:
                raise ValueError()
            con.execute("UPDATE marks SET score=?, max_score=?, teacher_comment=? WHERE id=? AND school_id=?",
                        (score, maximum, request.form.get("teacher_comment", "").strip(),
                         mark_id, school["id"]))
            con.commit()
            con.close()
            flash("Marks updated.", "success")
            return redirect(url_for("marks_page"))
        except (ValueError, TypeError):
            flash("Check the score and the maximum score.", "error")
        con.close()
        return redirect(url_for("mark_edit", mark_id=mark_id))
    con.close()
    return render_template("mark_edit.html", school=school, mark=mark)

@app.route("/school/marks/<int:mark_id>/delete", methods=["POST"])
@school_required
def mark_delete(mark_id):
    con = db()
    con.execute("DELETE FROM marks WHERE id=? AND school_id=?", (mark_id, session["school_id"]))
    con.commit()
    con.close()
    flash("Entry deleted.", "success")
    return redirect(url_for("marks_page"))

# ---------------- Reports: single, whole class, broadsheet ----------------
def watermark_for(school):
    wm = school["watermark_mode"] or "none"
    if wm == "badge" and not school["has_badge"]:
        wm = "none"
    return wm

def build_report(school, student, year, term):
    con = db()
    marks = con.execute("""SELECT * FROM marks WHERE school_id=? AND student_id=?
                           AND academic_year=? AND term=? ORDER BY subject""",
                        (school["id"], student["id"], year, term)).fetchall()
    con.close()
    assessed = []
    for m in marks:
        percent = (m["score"] / m["max_score"] * 100) if m["max_score"] else 0
        grade, descriptor = grade_for(school["id"], student["level"], percent)
        assessed.append({"subject": m["subject"], "score": m["score"], "max_score": m["max_score"],
                         "percent": round(percent, 1), "grade": grade, "descriptor": descriptor,
                         "comment": m["teacher_comment"]})
    average = round(sum(x["percent"] for x in assessed) / len(assessed), 1) if assessed else 0
    overall_grade, overall_descriptor = grade_for(school["id"], student["level"], average)
    return {"student": student, "marks": assessed, "average": average,
            "overall_grade": overall_grade, "overall_descriptor": overall_descriptor}

def students_in_class(school_id):
    """Students matching the 'cls' filter (value 'Level||Class'); empty filter means everyone."""
    level, _, class_name = request.args.get("cls", "").partition("||")
    sql = "SELECT %s FROM students WHERE school_id=?" % STUDENT_COLS
    params = [school_id]
    if level:
        sql += " AND level=?"
        params.append(level)
    if class_name:
        sql += " AND class_name=?"
        params.append(class_name)
    con = db()
    rows = con.execute(sql + " ORDER BY level,class_name,full_name", params).fetchall()
    con.close()
    return rows, class_name

@app.route("/school/reports")
@school_required
def reports_page():
    school = current_school()
    con = db()
    students = con.execute("SELECT %s FROM students WHERE school_id=? ORDER BY class_name,full_name" % STUDENT_COLS,
                           (school["id"],)).fetchall()
    pairs = con.execute("SELECT DISTINCT level, class_name FROM students WHERE school_id=? ORDER BY level,class_name",
                        (school["id"],)).fetchall()
    con.close()
    return render_template("reports.html", school=school, students=students, class_pairs=pairs,
                           terms=TERMS, year=datetime.now().year)

@app.route("/school/report/<int:student_id>")
@school_required
def report_card(student_id):
    school = current_school()
    year = request.args.get("year", str(datetime.now().year))
    term = request.args.get("term", "Term 1")
    con = db()
    student = con.execute("SELECT %s FROM students WHERE id=? AND school_id=?" % STUDENT_COLS,
                          (student_id, school["id"])).fetchone()
    con.close()
    if not student:
        abort(404)
    return render_template("report.html", school=school, reports=[build_report(school, student, year, term)],
                           year=year, term=term, terms=TERMS, wm=watermark_for(school))

@app.route("/school/reports/class")
@school_required
def class_reports():
    school = current_school()
    year = request.args.get("year", str(datetime.now().year))
    term = request.args.get("term", "Term 1")
    students, class_name = students_in_class(school["id"])
    if not students:
        flash("No students found for that selection.", "error")
        return redirect(url_for("reports_page"))
    reports = [build_report(school, s, year, term) for s in students]
    return render_template("report_class.html", school=school, reports=reports, year=year, term=term,
                           class_name=class_name, wm=watermark_for(school))

@app.route("/school/broadsheet")
@school_required
def broadsheet():
    school = current_school()
    year = request.args.get("year", str(datetime.now().year))
    term = request.args.get("term", "Term 1")
    students, class_name = students_in_class(school["id"])
    if not students:
        flash("No students found for that selection.", "error")
        return redirect(url_for("reports_page"))
    con = db()
    rows, subjects = [], set()
    for s in students:
        marks = con.execute("""SELECT subject, score, max_score FROM marks WHERE school_id=? AND student_id=?
                               AND academic_year=? AND term=?""", (school["id"], s["id"], year, term)).fetchall()
        scores = {m["subject"]: round(m["score"] / m["max_score"] * 100, 1) for m in marks if m["max_score"]}
        subjects.update(scores)
        avg = round(sum(scores.values()) / len(scores), 1) if scores else None
        rows.append({"student": s, "scores": scores, "average": avg, "position": "-",
                     "grade": grade_for(school["id"], s["level"], avg)[0] if avg is not None else "-"})
    con.close()
    ranked = sorted([r for r in rows if r["average"] is not None], key=lambda r: -r["average"])
    pos, prev = 0, None
    for i, r in enumerate(ranked, 1):
        if r["average"] != prev:
            pos, prev = i, r["average"]
        r["position"] = pos
    rows.sort(key=lambda r: (r["position"] == "-", r["position"] if r["position"] != "-" else 0,
                             r["student"]["full_name"]))
    return render_template("broadsheet.html", school=school, rows=rows, subjects=sorted(subjects),
                           year=year, term=term, class_name=class_name or "All students")

# ---------------- Grading bands ----------------
@app.route("/school/grading", methods=["GET", "POST"])
@school_required
def grading_page():
    school = current_school()
    levels = LEVELS
    con = db()
    if request.method == "POST":
        level = request.form.get("level")
        raw = request.form.get("bands", "")
        parsed = []
        try:
            for line in raw.splitlines():
                if not line.strip():
                    continue
                parts = [p.strip() for p in line.split("|")]
                if len(parts) != 3:
                    raise ValueError()
                parsed.append((float(parts[0]), parts[1], parts[2]))
            if not parsed or not (0 <= min(x[0] for x in parsed) <= 100):
                raise ValueError()
            con.execute("DELETE FROM grade_bands WHERE school_id=? AND level=?", (school["id"], level))
            for minimum, grade, descriptor in parsed:
                con.execute("INSERT INTO grade_bands(school_id,level,min_percent,grade,descriptor) VALUES(?,?,?,?,?)",
                            (school["id"], level, minimum, grade, descriptor))
            con.commit()
            flash("Grading bands saved. Confirm they match the applicable official guidance.", "success")
        except Exception:
            flash("Invalid format. Use one line per band: minimum percentage | grade | descriptor.", "error")
        con.close()
        return redirect(url_for("grading_page"))
    bands_text = {}
    for lv in levels:
        rows = con.execute("""SELECT min_percent, grade, descriptor FROM grade_bands
                              WHERE school_id=? AND level=? ORDER BY min_percent DESC""",
                           (school["id"], lv)).fetchall()
        use = rows or DEFAULT_BANDS
        bands_text[lv] = "\n".join("%g | %s | %s" % (r[0], r[1], r[2]) for r in use)
    con.close()
    return render_template("grading.html", school=school, levels=levels, bands=bands_text)

# ---------------- Built-in school pages (override files in /templates) ----------------
SCHOOL_PAGES = {}
SCHOOL_PAGES["school_base.html"] = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{% block title %}BUSAGWA Report Cards{% endblock %}</title>
<style>
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#f3f6fb;color:#1c2733}
header{background:#12355b;color:#fff;padding:12px 18px}
header .brand{font-weight:700;font-size:17px}
nav{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:8px}
nav a{color:#fff;text-decoration:none;font-size:15px;opacity:.92}
main{max-width:980px;margin:18px auto;padding:0 14px}
.card{background:#fff;border-radius:12px;padding:18px;box-shadow:0 2px 10px rgba(0,0,0,.07);margin-bottom:16px}
h1{font-size:21px;margin:0 0 10px}
h2{font-size:17px;margin:0 0 10px}
label{display:block;margin:10px 0 4px;font-weight:600;font-size:14px}
input,select,textarea{width:100%;padding:10px;border:1px solid #c5d0dc;border-radius:8px;font-size:16px;background:#fff}
input[type=checkbox],input[type=radio]{width:auto;margin-right:6px}
.opt{font-weight:500;display:block;margin:6px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:0 14px}
button,.btn{display:inline-block;padding:10px 16px;background:#1b6ec2;color:#fff;border:0;border-radius:8px;font-size:15px;font-weight:600;text-decoration:none;cursor:pointer;width:auto}
.btn.sm,button.sm{padding:6px 10px;font-size:13px}
.btn.red,button.red{background:#c0392b}
.btn.grey,button.grey{background:#6b7b8c}
.msg{padding:10px 12px;border-radius:8px;margin-bottom:10px;font-size:14px}
.msg.error{background:#fde8e8;color:#9b1c1c}
.msg.success{background:#e3f7e8;color:#176b2c}
.tablewrap{overflow-x:auto}
table{border-collapse:collapse;width:100%}
th,td{padding:8px 10px;border-bottom:1px solid #e3e9f0;text-align:left;font-size:14px;vertical-align:middle}
th{background:#eef3f9}
.thumb{width:44px;height:44px;border-radius:50%;object-fit:cover;background:#dfe7f0;display:inline-flex;align-items:center;justify-content:center;color:#6b7b8c;font-size:12px}
.muted{color:#5b6b7b;font-size:13px}
.inline{display:inline}
.row{display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.row input[type=file]{width:170px;font-size:12px;padding:4px}
footer{text-align:center;padding:16px;color:#5b6b7b;font-size:14px}
footer a{color:#1b6ec2;text-decoration:none}
@media print{.noprint{display:none!important}body{background:#fff}main{max-width:none;margin:0;padding:0}.card{box-shadow:none;padding:0}}
</style>
{% block head %}{% endblock %}
</head>
<body>
<header class="noprint">
  <div class="brand">{% if school is defined and school %}{{ school.name }}{% else %}BUSAGWA Report Cards{% endif %}</div>
  <nav>
    <a href="{{ url_for('school_dashboard') }}">Dashboard</a>
    <a href="{{ url_for('students_page') }}#register">+ Register student</a>
    <a href="{{ url_for('students_page') }}">Students</a>
    <a href="{{ url_for('marks_page') }}">Marks</a>
    <a href="{{ url_for('subjects_page') }}">Subjects</a>
    <a href="{{ url_for('reports_page') }}">Generate reports</a>
    <a href="{{ url_for('grading_page') }}">Grading</a>
    <a href="{{ url_for('school_profile') }}">Profile</a>
    <a href="{{ url_for('school_logout') }}">Logout</a>
  </nav>
</header>
<main>
  {% with messages = get_flashed_messages(with_categories=true) %}
    {% for category, message in messages %}<div class="msg noprint {{ category }}">{{ message }}</div>{% endfor %}
  {% endwith %}
  {% block content %}{% endblock %}
</main>
<p class="noprint" style="text-align:center;color:#8896a5;font-size:12px">Version {{ app_version }}</p>
<footer class="noprint">
  Help: {% for c in contacts %}<a href="tel:{{ c.tel }}">{{ c.display }}</a>{% if not loop.last %} &middot; {% endif %}{% endfor %}
</footer>
<script>
/* Shrinks chosen photos in the browser before upload (keeps the database small). */
document.querySelectorAll('input[type=file].shrink').forEach(function (inp) {
  inp.addEventListener('change', function () {
    var f = inp.files[0];
    if (!f || f.type.indexOf('image/') !== 0) return;
    var max = parseInt(inp.getAttribute('data-max') || '400', 10);
    var url = URL.createObjectURL(f);
    var img = new Image();
    img.onload = function () {
      var r = Math.min(1, max / Math.max(img.width, img.height));
      var c = document.createElement('canvas');
      c.width = Math.round(img.width * r);
      c.height = Math.round(img.height * r);
      var ctx = c.getContext('2d');
      var type = f.type === 'image/png' ? 'image/png' : 'image/jpeg';
      if (type === 'image/jpeg') { ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, c.width, c.height); }
      ctx.drawImage(img, 0, 0, c.width, c.height);
      c.toBlob(function (b) {
        try {
          if (b) {
            var dt = new DataTransfer();
            dt.items.add(new File([b], type === 'image/png' ? 'image.png' : 'image.jpg', {type: type}));
            inp.files = dt.files;
          }
        } catch (e) {}
        URL.revokeObjectURL(url);
      }, type, 0.85);
    };
    img.src = url;
  });
});
</script>
{% block scripts %}{% endblock %}
</body>
</html>
"""

SCHOOL_PAGES["marks.html"] = r"""{% extends "school_base.html" %}
{% block title %}Marks{% endblock %}
{% block content %}
<div class="card">
  <h1>Enter marks</h1>
  <p><a class="btn" href="{{ url_for('marks_class') }}">Enter marks for a whole class at once</a></p>
  {% if not students %}<p class="muted">No students yet. <a href="{{ url_for('students_page') }}#register">Register a student</a> first. You can already pick a level to see its subjects.</p>{% endif %}
  <form method="post" autocomplete="off">
    <div class="grid">
      <div><label>Level *</label>
        <select id="m_level" required>
          <option value="">Select level</option>
          {% for l in levels %}<option>{{ l }}</option>{% endfor %}
        </select></div>
      <div><label>Class</label>
        <select id="m_class"><option value="">All classes</option></select></div>
      <div><label>Student *</label>
        <select name="student_id" id="student_id" required><option value="">Select level first</option></select></div>
      <div><label>Academic year *</label><input name="academic_year" value="{{ year }}" required></div>
      <div><label>Term *</label>
        <select name="term">{% for t in terms %}<option>{{ t }}</option>{% endfor %}</select></div>
      <div><label>Subject *</label>
        <select name="subject_select" id="subject_select" required><option value="">Select level first</option></select></div>
      <div id="custom_wrap" style="display:none"><label>Type subject name *</label>
        <input name="subject_custom" id="subject_custom"></div>
      <div><label>Score *</label><input name="score" type="number" step="0.01" min="0" required></div>
      <div><label>Out of</label><input name="max_score" type="number" step="0.01" min="1" value="100"></div>
    </div>
    <label>Teacher comment (optional)</label>
    <textarea name="teacher_comment" rows="2"></textarea>
    <p style="margin-top:14px"><button type="submit">Save assessment</button></p>
  </form>
  <p class="muted">Choose the level first: the classes, students and subjects for that level then appear. Choose "Other" to type any subject.</p>
</div>

<div class="card">
  <h2>Recent entries (latest 50)</h2>
  <div class="tablewrap">
  <table>
    <tr><th>Student</th><th>Year / Term</th><th>Subject</th><th>Score</th><th>Comment</th><th></th></tr>
    {% for m in marks %}
    <tr><td>{{ m.full_name }}</td><td>{{ m.academic_year }} / {{ m.term }}</td><td>{{ m.subject }}</td>
        <td>{{ m.score }} / {{ m.max_score }}</td><td>{{ m.teacher_comment }}</td>
        <td class="row"><a class="btn sm grey" href="{{ url_for('mark_edit', mark_id=m.id) }}">Edit</a>
          <form class="inline" method="post" action="{{ url_for('mark_delete', mark_id=m.id) }}" onsubmit="return confirm('Delete this entry?')"><button class="sm red" type="submit">Delete</button></form></td></tr>
    {% else %}<tr><td colspan="6" class="muted">No marks yet.</td></tr>{% endfor %}
  </table>
  </div>
</div>
{% endblock %}
{% block scripts %}
<script>
var STUDENTS = {{ students_data|tojson }};
var SUBJECTS = {{ subjects|tojson }};
var EXTRA = {{ extra|tojson }};
var lv = document.getElementById('m_level');
var cl = document.getElementById('m_class');
var stu = document.getElementById('student_id');
var sub = document.getElementById('subject_select');
var wrap = document.getElementById('custom_wrap');
var custom = document.getElementById('subject_custom');
function opt(v, t) { var o = document.createElement('option'); o.value = v; o.textContent = t; return o; }
function toggleCustom() {
  var on = sub.value === '__other';
  wrap.style.display = on ? 'block' : 'none';
  custom.required = on;
}
function fillClasses() {
  var seen = {};
  cl.innerHTML = '';
  cl.appendChild(opt('', 'All classes'));
  STUDENTS.forEach(function (s) {
    if (s.level === lv.value && !seen[s.cls]) { seen[s.cls] = 1; cl.appendChild(opt(s.cls, s.cls)); }
  });
}
function fillStudents() {
  var n = 0;
  stu.innerHTML = '';
  stu.appendChild(opt('', lv.value ? 'Select student' : 'Select level first'));
  STUDENTS.forEach(function (s) {
    if (s.level === lv.value && (!cl.value || s.cls === cl.value)) {
      stu.appendChild(opt(s.id, s.name + ' (' + s.adm + ')')); n++;
    }
  });
  if (lv.value && !n) { stu.options[0].textContent = 'No students here - register one first'; }
}
function addExtras() {
  var ex = EXTRA[lv.value] || {}, names = [], seen = {};
  Object.keys(ex).forEach(function (k) {
    if (k === '' || !cl.value || k === cl.value) {
      ex[k].forEach(function (n) { if (!seen[n]) { seen[n] = 1; names.push(n); } });
    }
  });
  if (names.length) {
    var og = document.createElement('optgroup');
    og.label = 'Added by your school';
    names.forEach(function (n) { og.appendChild(opt(n, n)); });
    sub.appendChild(og);
  }
}
function fillSubjects() {
  sub.innerHTML = '';
  sub.appendChild(opt('', lv.value ? 'Select subject' : 'Select level first'));
  (SUBJECTS[lv.value] || []).forEach(function (g) {
    var og = document.createElement('optgroup');
    og.label = g[0];
    g[1].forEach(function (n) { og.appendChild(opt(n, n)); });
    sub.appendChild(og);
  });
  addExtras();
  if (lv.value) { sub.appendChild(opt('__other', 'Other (type your own)')); }
  toggleCustom();
}
lv.addEventListener('change', function () { fillClasses(); fillStudents(); fillSubjects(); });
cl.addEventListener('change', function () {
  fillStudents();
  var k = sub.value; fillSubjects(); sub.value = k; toggleCustom();
});
sub.addEventListener('change', toggleCustom);
if (STUDENTS.length) { lv.value = STUDENTS[0].level; }
if (lv.value) { fillClasses(); fillStudents(); fillSubjects(); }
</script>
{% endblock %}
"""

SCHOOL_PAGES["marks_class.html"] = r"""{% extends "school_base.html" %}
{% block title %}Class marks{% endblock %}
{% block content %}
<div class="card">
  <h1>Enter marks for a whole class</h1>
  <p class="muted">1. Choose level, class, term and subject. 2. Tap "Show class sheet". 3. Type each learner's score and save once.</p>
  <form method="get" autocomplete="off">
    <div class="grid">
      <div><label>Level *</label>
        <select name="level" id="level" required>
          <option value="">Select level</option>
          {% for l in levels %}<option>{{ l }}</option>{% endfor %}
        </select></div>
      <div><label>Class *</label>
        <select name="cls" id="cls" required><option value="">Select level first</option></select></div>
      <div><label>Academic year *</label><input name="academic_year" value="{{ year }}" required></div>
      <div><label>Term *</label>
        <select name="term">{% for t in terms %}<option {% if t == term %}selected{% endif %}>{{ t }}</option>{% endfor %}</select></div>
      <div><label>Subject *</label>
        <select name="subject_select" id="subject_select" required><option value="">Select level first</option></select></div>
      <div id="custom_wrap" style="display:none"><label>Type subject name *</label>
        <input name="subject_custom" id="subject_custom" value="{{ sel.subject_custom }}"></div>
      <div><label>Out of</label><input name="max_score" type="number" step="0.01" min="1" value="{{ '%g' % maximum }}"></div>
    </div>
    <p style="margin-top:14px"><button type="submit">Show class sheet</button>
      <a class="btn grey" href="{{ url_for('marks_page') }}">One learner instead</a></p>
  </form>
</div>

{% if asked and not students %}
<div class="card"><p class="muted">No students found in {{ sel.level }} - {{ sel.cls }}. <a href="{{ url_for('students_page') }}#register">Register students</a> first.</p></div>
{% endif %}

{% if show_sheet %}
<div class="card">
  <h2>{{ sel.level }} - {{ sel.cls }} &middot; {{ subject }} &middot; {{ term }} {{ year }}</h2>
  <form method="post">
    {% for k, v in keep.items() %}<input type="hidden" name="{{ k }}" value="{{ v }}">{% endfor %}
    <div class="tablewrap">
    <table>
      <tr><th>#</th><th>Learner</th><th>Score (out of {{ '%g' % maximum }})</th><th>Comment</th></tr>
      {% for s in students %}
      {% set e = existing.get(s.id) %}
      <tr>
        <td>{{ loop.index }}</td>
        <td>{{ s.full_name }}<div class="muted">{{ s.admission_no }}</div></td>
        <td><input type="number" step="0.01" min="0" max="{{ maximum }}" name="score_{{ s.id }}" value="{{ ('%g' % e.score) if e else '' }}" style="width:110px"></td>
        <td><input name="comment_{{ s.id }}" value="{{ e.comment if e else '' }}"></td>
      </tr>
      {% endfor %}
    </table>
    </div>
    <p style="margin-top:14px"><button type="submit">Save all marks</button></p>
    <p class="muted">Leave a score empty to skip that learner. Saving again for the same subject and term updates the marks.</p>
  </form>
</div>
{% endif %}
{% endblock %}
{% block scripts %}
<script>
var PAIRS = {{ pairs|tojson }};
var SUBJECTS = {{ subjects|tojson }};
var EXTRA = {{ extra|tojson }};
var SEL = {{ sel|tojson }};
var lv = document.getElementById('level');
var cl = document.getElementById('cls');
var sub = document.getElementById('subject_select');
var wrap = document.getElementById('custom_wrap');
var custom = document.getElementById('subject_custom');
function opt(v, t) { var o = document.createElement('option'); o.value = v; o.textContent = t; return o; }
function toggleCustom() {
  var on = sub.value === '__other';
  wrap.style.display = on ? 'block' : 'none';
  custom.required = on;
}
function fillClasses() {
  cl.innerHTML = '';
  cl.appendChild(opt('', lv.value ? 'Select class' : 'Select level first'));
  var n = 0;
  PAIRS.forEach(function (p) { if (p.level === lv.value) { cl.appendChild(opt(p.cls, p.cls)); n++; } });
  if (lv.value && !n) { cl.options[0].textContent = 'No classes yet - register students first'; }
}
function addExtras() {
  var ex = EXTRA[lv.value] || {}, names = [], seen = {};
  Object.keys(ex).forEach(function (k) {
    if (k === '' || !cl.value || k === cl.value) {
      ex[k].forEach(function (n) { if (!seen[n]) { seen[n] = 1; names.push(n); } });
    }
  });
  if (names.length) {
    var og = document.createElement('optgroup');
    og.label = 'Added by your school';
    names.forEach(function (n) { og.appendChild(opt(n, n)); });
    sub.appendChild(og);
  }
}
function fillSubjects() {
  sub.innerHTML = '';
  sub.appendChild(opt('', lv.value ? 'Select subject' : 'Select level first'));
  (SUBJECTS[lv.value] || []).forEach(function (g) {
    var og = document.createElement('optgroup');
    og.label = g[0];
    g[1].forEach(function (n) { og.appendChild(opt(n, n)); });
    sub.appendChild(og);
  });
  addExtras();
  if (lv.value) { sub.appendChild(opt('__other', 'Other (type your own)')); }
  toggleCustom();
}
lv.addEventListener('change', function () { fillClasses(); fillSubjects(); });
sub.addEventListener('change', toggleCustom);
cl.addEventListener('change', function () { var k = sub.value; fillSubjects(); sub.value = k; toggleCustom(); });
if (SEL.level) {
  lv.value = SEL.level; fillClasses(); fillSubjects();
  cl.value = SEL.cls;
  fillSubjects();
  sub.value = SEL.subject_select;
  toggleCustom();
}
</script>
{% endblock %}
"""

SCHOOL_PAGES["subjects.html"] = r"""{% extends "school_base.html" %}
{% block title %}Subjects{% endblock %}
{% block content %}
<div class="card">
  <h1>Subjects by level and class</h1>
  <p class="muted">Every level already has the standard Uganda subjects. Add your own here for a whole level, or for one class only. They then appear in the subject list when you enter marks.</p>
  <form method="post" autocomplete="off">
    <div class="grid">
      <div><label>Level *</label>
        <select name="level" id="level" required>
          <option value="">Select level</option>
          {% for l in levels %}<option>{{ l }}</option>{% endfor %}
        </select></div>
      <div><label>Class (optional)</label>
        <input name="cls" id="cls" list="classlist" placeholder="Empty = all classes in the level">
        <datalist id="classlist"></datalist></div>
    </div>
    <label>Subjects to add * (one per line, or separate with commas)</label>
    <textarea name="names" rows="4" required placeholder="Robotics&#10;Chess club"></textarea>
    <p style="margin-top:14px"><button type="submit">Add subjects</button></p>
  </form>
</div>

{% for l in levels %}
<div class="card">
  <h2>{{ l }}</h2>
  <p class="muted"><b>Built-in:</b> {{ defaults[l]|join(', ') }}</p>
  {% if added.get(l) %}
  <div class="tablewrap">
  <table>
    <tr><th>Subject you added</th><th>Applies to</th><th></th></tr>
    {% for r in added[l] %}
    <tr>
      <td>{{ r.subject }}</td>
      <td>{{ r.class_name if r.class_name else 'All classes' }}</td>
      <td><form class="inline" method="post" action="{{ url_for('subject_delete', subject_id=r.id) }}" onsubmit="return confirm('Remove this subject from the list?')"><button class="sm red" type="submit">Remove</button></form></td>
    </tr>
    {% endfor %}
  </table>
  </div>
  {% else %}<p class="muted">Nothing added yet for this level.</p>{% endif %}
</div>
{% endfor %}
{% endblock %}
{% block scripts %}
<script>
var CLASSES = {{ classes|tojson }};
var lvl = document.getElementById('level'), dl = document.getElementById('classlist');
lvl.addEventListener('change', function () {
  dl.innerHTML = '';
  (CLASSES[lvl.value] || []).forEach(function (c) {
    var o = document.createElement('option'); o.value = c; dl.appendChild(o);
  });
});
</script>
{% endblock %}
"""

SCHOOL_PAGES["school_profile.html"] = r"""{% extends "school_base.html" %}
{% block title %}School profile{% endblock %}
{% block content %}
<div class="card">
  <h1>School profile</h1>
  <form method="post" enctype="multipart/form-data" autocomplete="off">
    <div class="grid">
      <div><label>School name *</label><input name="name" value="{{ school.name }}" required></div>
      <div><label>Motto</label><input name="motto" value="{{ school.motto }}"></div>
      <div><label>Address</label><input name="address" value="{{ school.address }}"></div>
      <div><label>Phone</label><input name="phone" value="{{ school.phone }}"></div>
      <div><label>Email</label><input name="email" value="{{ school.email }}"></div>
    </div>

    <h2 style="margin-top:20px">School badge (optional)</h2>
    {% if school.has_badge %}
      <p><img src="{{ url_for('school_badge') }}" alt="badge" style="max-height:90px"></p>
      <label class="opt"><input type="checkbox" name="remove_badge" value="1"> Remove current badge</label>
    {% endif %}
    <label>Upload badge image (JPG, PNG or WEBP)</label>
    <input type="file" name="badge" accept="image/*" class="shrink" data-max="600">
    <label>Or badge image link (optional)</label>
    <input name="logo_url" value="{{ school.logo_url }}" placeholder="https://...">

    <h2 style="margin-top:20px">Watermark on report cards (optional)</h2>
    <label class="opt"><input type="radio" name="watermark_mode" value="none" {% if school.watermark_mode in (none, '', 'none') %}checked{% endif %}> No watermark</label>
    <label class="opt"><input type="radio" name="watermark_mode" value="badge" {% if school.watermark_mode == 'badge' %}checked{% endif %}> Use the school badge</label>
    <label class="opt"><input type="radio" name="watermark_mode" value="text" {% if school.watermark_mode == 'text' %}checked{% endif %}> Use text</label>
    <label>Watermark text (leave empty to use the school name)</label>
    <input name="watermark_text" value="{{ school.watermark_text }}">

    <p style="margin-top:16px"><button type="submit">Save profile</button></p>
  </form>
</div>
{% endblock %}
"""

SCHOOL_PAGES["school_dashboard.html"] = r"""{% extends "school_base.html" %}
{% block title %}Dashboard{% endblock %}
{% block head %}
<style>
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:16px}
.stat{background:#fff;border-radius:12px;padding:14px;box-shadow:0 2px 10px rgba(0,0,0,.07);text-align:center}
.stat b{display:block;font-size:28px;color:#12355b}
.actions{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px;margin-bottom:16px}
.action{display:block;background:#1b6ec2;color:#fff;text-decoration:none;border-radius:12px;padding:18px;font-weight:700;font-size:17px}
.action small{display:block;font-weight:400;opacity:.92;margin-top:4px;font-size:13px}
.action.g{background:#25a244}
.action.o{background:#e67e22}
.action.p{background:#6c4ab6}
.action.t{background:#16808d}
.action.s{background:#6b7b8c}
</style>
{% endblock %}
{% block content %}
<div class="card">
  <h1>Welcome, {{ school.name }}</h1>
  <p class="muted">School access code (needed to log in): <strong>{{ school.access_code }}</strong></p>
</div>
<div class="stats">
  <div class="stat"><b>{{ students }}</b>Students</div>
  <div class="stat"><b>{{ marks }}</b>Marks entered</div>
</div>
<div class="actions">
  <a class="action g" href="{{ url_for('students_page') }}#register">+ Register student<small>Add a child, with optional photo</small></a>
  <a class="action" href="{{ url_for('students_page') }}">Students<small>Search, edit or delete students</small></a>
  <a class="action o" href="{{ url_for('marks_page') }}">Enter / edit marks<small>Subjects follow the learner's level</small></a>
  <a class="action t" href="{{ url_for('subjects_page') }}">Subjects<small>Add subjects for a level or a class</small></a>
  <a class="action o" href="{{ url_for('marks_class') }}">Enter marks by class<small>Pick level, class and subject, then fill one sheet</small></a>
  <a class="action p" href="{{ url_for('reports_page') }}">Generate report cards<small>One child, a whole class, or a broadsheet</small></a>
  <a class="action t" href="{{ url_for('grading_page') }}">Grading<small>Set grade bands per level</small></a>
  <a class="action s" href="{{ url_for('school_profile') }}">School profile<small>Badge, watermark and details</small></a>
</div>
<div class="card">
  <h2>Students</h2>
  <div class="tablewrap">
  <table>
    <tr><th>Name</th><th>Class</th><th></th></tr>
    {% for s in latest %}
    <tr>
      <td>{{ s.full_name }}<div class="muted">{{ s.admission_no }}</div></td>
      <td>{{ s.level }} - {{ s.class_name }}</td>
      <td class="row">
        <a class="btn sm grey" href="{{ url_for('student_edit', student_id=s.id) }}">Edit</a>
        <a class="btn sm" href="{{ url_for('report_card', student_id=s.id) }}">Report card</a>
      </td>
    </tr>
    {% else %}<tr><td colspan="3" class="muted">No students yet. Tap "Register student" above.</td></tr>{% endfor %}
  </table>
  </div>
</div>
{% endblock %}
"""

SCHOOL_PAGES["students.html"] = r"""{% extends "school_base.html" %}
{% block title %}Students{% endblock %}
{% block content %}
<div class="card" id="register">
  <h1>Register student</h1>
  <form method="post" enctype="multipart/form-data" autocomplete="off">
    <div class="grid">
      <div><label>Admission number *</label><input name="admission_no" required></div>
      <div><label>Full name *</label><input name="full_name" required></div>
      <div><label>Gender</label>
        <select name="gender"><option value="">-</option><option>Male</option><option>Female</option></select></div>
      <div><label>Level *</label>
        <select name="level" id="level" required>
          <option value="">Select level</option>
          {% for l in levels %}<option>{{ l }}</option>{% endfor %}
        </select></div>
      <div><label>Class *</label>
        <input name="class_name" id="class_name" list="classlist" required placeholder="e.g. P.5, S.2">
        <datalist id="classlist"></datalist></div>
      <div><label>Stream</label><input name="stream" placeholder="e.g. A, Blue"></div>
      <div><label>Date of birth</label><input type="date" name="date_of_birth"></div>
      <div><label>Photo (optional)</label>
        <input type="file" name="photo" accept="image/*" class="shrink" data-max="400"></div>
    </div>
    <p style="margin-top:14px"><button type="submit">Register student</button></p>
  </form>
</div>

<div class="card">
  <h2>All students (<span id="count">{{ students|length }}</span>)</h2>
  <div class="grid">
    <div><input id="q" placeholder="Search by name or admission number"></div>
    <div><select id="lvlfilter"><option value="">All levels</option>{% for l in levels %}<option>{{ l }}</option>{% endfor %}</select></div>
  </div>
  <div class="tablewrap" style="margin-top:10px">
  <table id="list">
    <tr><th>Photo</th><th>Adm. no</th><th>Name</th><th>Level / Class</th><th>Actions</th></tr>
    {% for s in students %}
    <tr data-text="{{ (s.full_name ~ ' ' ~ s.admission_no)|lower }}" data-level="{{ s.level }}">
      <td>{% if s.has_photo %}<img class="thumb" src="{{ url_for('student_photo', student_id=s.id) }}" alt="">{% else %}<span class="thumb">none</span>{% endif %}</td>
      <td>{{ s.admission_no }}</td>
      <td>{{ s.full_name }}</td>
      <td>{{ s.level }} - {{ s.class_name }}{% if s.stream %} {{ s.stream }}{% endif %}</td>
      <td class="row">
        <a class="btn sm grey" href="{{ url_for('student_edit', student_id=s.id) }}">Edit</a>
        <a class="btn sm" href="{{ url_for('report_card', student_id=s.id) }}">Report card</a>
        <form class="inline" method="post" action="{{ url_for('student_delete', student_id=s.id) }}"
              onsubmit="return confirm('Delete this student and all their marks?')">
          <button class="sm red" type="submit">Delete</button>
        </form>
      </td>
    </tr>
    {% else %}<tr><td colspan="5" class="muted">No students yet. Use the form above to register one.</td></tr>{% endfor %}
  </table>
  </div>
</div>
{% endblock %}
{% block scripts %}
<script>
var CLASSES = {{ classes|tojson }};
var lvl = document.getElementById('level'), dl = document.getElementById('classlist');
lvl.addEventListener('change', function () {
  dl.innerHTML = '';
  (CLASSES[lvl.value] || []).forEach(function (c) {
    var o = document.createElement('option'); o.value = c; dl.appendChild(o);
  });
});
var q = document.getElementById('q'), lf = document.getElementById('lvlfilter');
function applyFilter() {
  var text = q.value.trim().toLowerCase(), level = lf.value, n = 0;
  document.querySelectorAll('#list tr[data-text]').forEach(function (tr) {
    var show = tr.getAttribute('data-text').indexOf(text) !== -1 && (!level || tr.getAttribute('data-level') === level);
    tr.style.display = show ? '' : 'none';
    if (show) { n++; }
  });
  document.getElementById('count').textContent = n;
}
q.addEventListener('input', applyFilter);
lf.addEventListener('change', applyFilter);
</script>
{% endblock %}
"""

SCHOOL_PAGES["student_edit.html"] = r"""{% extends "school_base.html" %}
{% block title %}Edit student{% endblock %}
{% block content %}
<div class="card">
  <h1>Edit student</h1>
  <form method="post" enctype="multipart/form-data" autocomplete="off">
    <div class="grid">
      <div><label>Admission number *</label><input name="admission_no" value="{{ student.admission_no }}" required></div>
      <div><label>Full name *</label><input name="full_name" value="{{ student.full_name }}" required></div>
      <div><label>Gender</label>
        <select name="gender">
          <option value="">-</option>
          <option {% if student.gender == 'Male' %}selected{% endif %}>Male</option>
          <option {% if student.gender == 'Female' %}selected{% endif %}>Female</option>
        </select></div>
      <div><label>Level *</label>
        <select name="level" id="level" required>
          {% for l in levels %}<option {% if l == student.level %}selected{% endif %}>{{ l }}</option>{% endfor %}
        </select></div>
      <div><label>Class *</label>
        <input name="class_name" list="classlist" value="{{ student.class_name }}" required>
        <datalist id="classlist"></datalist></div>
      <div><label>Stream</label><input name="stream" value="{{ student.stream }}"></div>
      <div><label>Date of birth</label><input type="date" name="date_of_birth" value="{{ student.date_of_birth }}"></div>
    </div>
    <h2 style="margin-top:18px">Photo (optional)</h2>
    {% if student.has_photo %}
      <p><img src="{{ url_for('student_photo', student_id=student.id) }}" alt="" style="width:100px;height:120px;object-fit:cover;border:1px solid #999"></p>
      <label class="opt"><input type="checkbox" name="remove_photo" value="1"> Remove this photo</label>
    {% endif %}
    <label>{% if student.has_photo %}Replace photo{% else %}Upload photo{% endif %}</label>
    <input type="file" name="photo" accept="image/*" class="shrink" data-max="400">
    <p style="margin-top:16px" class="row">
      <button type="submit">Save changes</button>
      <a class="btn grey" href="{{ url_for('students_page') }}">Cancel</a>
    </p>
  </form>
</div>
{% endblock %}
{% block scripts %}
<script>
var CLASSES = {{ classes|tojson }};
var lvl = document.getElementById('level'), dl = document.getElementById('classlist');
function fillClasses() {
  dl.innerHTML = '';
  (CLASSES[lvl.value] || []).forEach(function (c) {
    var o = document.createElement('option'); o.value = c; dl.appendChild(o);
  });
}
lvl.addEventListener('change', fillClasses);
fillClasses();
</script>
{% endblock %}
"""

SCHOOL_PAGES["mark_edit.html"] = r"""{% extends "school_base.html" %}
{% block title %}Edit marks{% endblock %}
{% block content %}
<div class="card">
  <h1>Edit marks</h1>
  <p><strong>{{ mark.full_name }}</strong> ({{ mark.admission_no }})<br>
     {{ mark.subject }} &middot; {{ mark.term }}, {{ mark.academic_year }}</p>
  <form method="post">
    <div class="grid">
      <div><label>Score *</label><input name="score" type="number" step="0.01" min="0" value="{{ mark.score }}" required></div>
      <div><label>Out of</label><input name="max_score" type="number" step="0.01" min="1" value="{{ mark.max_score }}"></div>
    </div>
    <label>Teacher comment</label>
    <textarea name="teacher_comment" rows="2">{{ mark.teacher_comment }}</textarea>
    <p style="margin-top:16px" class="row">
      <button type="submit">Save changes</button>
      <a class="btn grey" href="{{ url_for('marks_page') }}">Cancel</a>
    </p>
    <p class="muted">To change the subject, term or year, delete this entry and enter it again.</p>
  </form>
</div>
{% endblock %}
"""

SCHOOL_PAGES["reports.html"] = r"""{% extends "school_base.html" %}
{% block title %}Generate report cards{% endblock %}
{% block content %}
<div class="card">
  <h1>Generate report cards</h1>
  <form method="get" action="{{ url_for('class_reports') }}">
    <div class="grid">
      <div><label>Academic year</label><input name="year" id="year" value="{{ year }}"></div>
      <div><label>Term</label><select name="term" id="term">{% for t in terms %}<option>{{ t }}</option>{% endfor %}</select></div>
      <div><label>Class</label>
        <select name="cls">
          <option value="">All students</option>
          {% for p in class_pairs %}<option value="{{ p.level }}||{{ p.class_name }}">{{ p.level }} - {{ p.class_name }}</option>{% endfor %}
        </select></div>
    </div>
    <p class="row" style="margin-top:14px">
      <button type="submit">Generate for whole class</button>
      <button type="submit" class="grey" formaction="{{ url_for('broadsheet') }}">Class broadsheet (positions)</button>
    </p>
    <p class="muted">Whole-class cards open on one page, one card per page, ready to print or save as PDF.</p>
  </form>
</div>
<div class="card">
  <h2>Single report card</h2>
  <div class="tablewrap">
  <table>
    <tr><th>Photo</th><th>Name</th><th>Level / Class</th><th></th></tr>
    {% for s in students %}
    <tr>
      <td>{% if s.has_photo %}<img class="thumb" src="{{ url_for('student_photo', student_id=s.id) }}" alt="">{% else %}<span class="thumb">none</span>{% endif %}</td>
      <td>{{ s.full_name }}<div class="muted">{{ s.admission_no }}</div></td>
      <td>{{ s.level }} - {{ s.class_name }}</td>
      <td><a class="btn sm view" href="{{ url_for('report_card', student_id=s.id) }}">Generate report card</a></td>
    </tr>
    {% else %}<tr><td colspan="4" class="muted">No students yet. <a href="{{ url_for('students_page') }}#register">Register a student</a>.</td></tr>{% endfor %}
  </table>
  </div>
</div>
{% endblock %}
{% block scripts %}
<script>
document.querySelectorAll('a.view').forEach(function (a) {
  a.addEventListener('click', function (e) {
    e.preventDefault();
    location.href = a.getAttribute('href') + '?year=' + encodeURIComponent(document.getElementById('year').value)
      + '&term=' + encodeURIComponent(document.getElementById('term').value);
  });
});
</script>
{% endblock %}
"""

SCHOOL_PAGES["report_style.html"] = r"""<style>
.sheet{position:relative;z-index:1;background:transparent;border:2px solid #12355b;padding:18px;border-radius:6px}
.pb{margin-bottom:18px}
.head{display:flex;align-items:center;gap:14px;border-bottom:3px double #12355b;padding-bottom:12px;margin-bottom:12px}
.head img.badge{height:80px;max-width:110px;object-fit:contain}
.head .mid{flex:1;text-align:center}
.head .mid h1{margin:0;font-size:24px;text-transform:uppercase;color:#12355b}
.head .mid p{margin:2px 0;font-size:13px}
.title{text-align:center;font-weight:700;font-size:17px;margin:8px 0 12px;text-transform:uppercase}
.who{display:flex;gap:14px;align-items:flex-start;margin-bottom:12px}
.who img.photo{width:100px;height:120px;object-fit:cover;border:1px solid #888}
.who .info{flex:1;display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:4px 14px;font-size:14px}
.sheet table th,.sheet table td{border:1px solid #9fb0c3;background:transparent}
.sheet table th{background:rgba(238,243,249,.85)}
.summary{margin-top:12px;font-size:15px;font-weight:700}
.sign{display:flex;gap:20px;margin-top:38px;font-size:13px}
.sign div{flex:1;border-top:1px solid #333;padding-top:4px;text-align:center}
.wm{position:fixed;top:0;left:0;right:0;bottom:0;display:flex;align-items:center;justify-content:center;pointer-events:none;z-index:0}
.wm img{width:55%;max-width:480px;opacity:.09}
.wm span{font-size:72px;font-weight:800;transform:rotate(-30deg);color:rgba(18,53,91,.09);text-align:center;text-transform:uppercase;line-height:1.1}
@media print{.sheet{border:2px solid #12355b}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}.pb{break-after:page;margin:0}.pb:last-child{break-after:auto}}
</style>
"""

SCHOOL_PAGES["report_watermark.html"] = r"""{% if wm == 'badge' %}
  <div class="wm"><img src="{% if school.has_badge %}{{ url_for('school_badge') }}{% else %}{{ school.logo_url }}{% endif %}" alt=""></div>
{% elif wm == 'text' %}
  <div class="wm"><span>{{ school.watermark_text or school.name }}</span></div>
{% endif %}
"""

SCHOOL_PAGES["report_sheet.html"] = r"""<div class="pb"><div class="sheet">
  <div class="head">
    {% if school.has_badge %}<img class="badge" src="{{ url_for('school_badge') }}" alt="">
    {% elif school.logo_url %}<img class="badge" src="{{ school.logo_url }}" alt="">{% endif %}
    <div class="mid">
      <h1>{{ school.name }}</h1>
      {% if school.motto %}<p><em>"{{ school.motto }}"</em></p>{% endif %}
      <p>{{ school.address }}{% if school.phone %} &middot; Tel: {{ school.phone }}{% endif %}{% if school.email %} &middot; {{ school.email }}{% endif %}</p>
    </div>
  </div>
  <div class="title">Report card - {{ term }}, {{ year }}</div>
  <div class="who">
    {% if r.student.has_photo %}<img class="photo" src="{{ url_for('student_photo', student_id=r.student.id) }}" alt="">{% endif %}
    <div class="info">
      <div><strong>Name:</strong> {{ r.student.full_name }}</div>
      <div><strong>Adm. no:</strong> {{ r.student.admission_no }}</div>
      <div><strong>Level:</strong> {{ r.student.level }}</div>
      <div><strong>Class:</strong> {{ r.student.class_name }}{% if r.student.stream %} {{ r.student.stream }}{% endif %}</div>
      {% if r.student.gender %}<div><strong>Gender:</strong> {{ r.student.gender }}</div>{% endif %}
      {% if r.student.date_of_birth %}<div><strong>Date of birth:</strong> {{ r.student.date_of_birth }}</div>{% endif %}
    </div>
  </div>
  <div class="tablewrap">
  <table>
    <tr><th>Subject</th><th>Score</th><th>Out of</th><th>%</th><th>Grade</th><th>Descriptor</th><th>Teacher's comment</th></tr>
    {% for m in r.marks %}
    <tr><td>{{ m.subject }}</td><td>{{ m.score }}</td><td>{{ m.max_score }}</td><td>{{ m.percent }}</td>
        <td><strong>{{ m.grade }}</strong></td><td>{{ m.descriptor }}</td><td>{{ m.comment }}</td></tr>
    {% else %}<tr><td colspan="7" class="muted">No marks entered for {{ term }} {{ year }}.</td></tr>{% endfor %}
  </table>
  </div>
  {% if r.marks %}
  <div class="summary">Average: {{ r.average }}% &nbsp;|&nbsp; Overall grade: {{ r.overall_grade }} ({{ r.overall_descriptor }})</div>
  {% endif %}
  <div class="sign"><div>Class teacher</div><div>Head teacher</div><div>Parent / Guardian</div></div>
</div></div>
"""

SCHOOL_PAGES["report.html"] = r"""{% extends "school_base.html" %}
{% block title %}Report card{% endblock %}
{% block head %}{% include "report_style.html" %}{% endblock %}
{% block content %}
<div class="card noprint">
  <form method="get" class="row">
    <input name="year" value="{{ year }}" style="width:110px">
    <select name="term" style="width:130px">{% for t in terms %}<option {% if t == term %}selected{% endif %}>{{ t }}</option>{% endfor %}</select>
    <button type="submit">Show</button>
    <button type="button" class="grey" onclick="window.print()">Print / Save PDF</button>
    <a class="btn grey" href="{{ url_for('reports_page') }}">Back</a>
  </form>
</div>
{% include "report_watermark.html" %}
{% for r in reports %}{% include "report_sheet.html" %}{% endfor %}
{% endblock %}
"""

SCHOOL_PAGES["report_class.html"] = r"""{% extends "school_base.html" %}
{% block title %}Class report cards{% endblock %}
{% block head %}{% include "report_style.html" %}{% endblock %}
{% block content %}
<div class="card noprint">
  <h2>{{ class_name or 'All students' }} - {{ term }}, {{ year }} ({{ reports|length }} report cards)</h2>
  <p class="row">
    <button type="button" onclick="window.print()">Print all / Save as PDF</button>
    <a class="btn grey" href="{{ url_for('reports_page') }}">Back</a>
  </p>
</div>
{% include "report_watermark.html" %}
{% for r in reports %}{% include "report_sheet.html" %}{% endfor %}
{% endblock %}
"""

SCHOOL_PAGES["broadsheet.html"] = r"""{% extends "school_base.html" %}
{% block title %}Class broadsheet{% endblock %}
{% block content %}
<div class="card">
  <h1>{{ school.name }}</h1>
  <h2>Broadsheet - {{ class_name }} - {{ term }}, {{ year }}</h2>
  <p class="row noprint">
    <button type="button" onclick="window.print()">Print / Save PDF</button>
    <a class="btn grey" href="{{ url_for('reports_page') }}">Back</a>
  </p>
  <div class="tablewrap">
  <table>
    <tr><th>Pos</th><th>Name</th>{% for s in subjects %}<th>{{ s }}</th>{% endfor %}<th>Average %</th><th>Grade</th></tr>
    {% for r in rows %}
    <tr><td>{{ r.position }}</td><td>{{ r.student.full_name }}</td>
      {% for s in subjects %}<td>{{ r.scores.get(s, '-') }}</td>{% endfor %}
      <td><strong>{{ r.average if r.average is not none else '-' }}</strong></td><td>{{ r.grade }}</td></tr>
    {% endfor %}
  </table>
  </div>
  <p class="muted">Subject columns show percentages. Positions are by average; equal averages share a position.</p>
</div>
{% endblock %}
"""

SCHOOL_PAGES["grading.html"] = r"""{% extends "school_base.html" %}
{% block title %}Grading{% endblock %}
{% block content %}
<div class="card">
  <h1>Grading bands</h1>
  <p class="muted">Choose a level, then edit its bands. One line per band: <b>minimum % | grade | descriptor</b>. A learner gets the first band whose minimum they reach.</p>
  <form method="post">
    <label>Level</label>
    <select name="level" id="glevel">{% for l in levels %}<option>{{ l }}</option>{% endfor %}</select>
    <label>Bands</label>
    <textarea name="bands" id="gbands" rows="9" style="width:100%;padding:10px;border:1px solid #c5d0dc;border-radius:8px;font-size:15px;font-family:monospace"></textarea>
    <p><button type="submit">Save bands for this level</button></p>
  </form>
</div>
{% endblock %}
{% block scripts %}
<script>
var BANDS = {{ bands|tojson }};
var gl = document.getElementById('glevel'), gb = document.getElementById('gbands');
function showBands() { gb.value = BANDS[gl.value] || ''; }
gl.addEventListener('change', showBands);
showBands();
</script>
{% endblock %}
"""

INLINE_TEMPLATES.update(SCHOOL_PAGES)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
