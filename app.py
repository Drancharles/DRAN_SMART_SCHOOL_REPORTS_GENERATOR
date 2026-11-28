import os
import secrets
import sqlite3
from functools import wraps
from datetime import datetime
from jinja2 import ChoiceLoader, DictLoader
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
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

CONTACTS = [
    {"display": "+256 740 737 550", "tel": "+256740737550"},
    {"display": "+256 756 222 160", "tel": "+256756222160"},
]

app = Flask(__name__)
app.secret_key = get_secret_key()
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
    return {"contacts": CONTACTS}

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
        school = con.execute("SELECT * FROM schools WHERE id=? AND active=1",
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
    school = con.execute("SELECT * FROM schools WHERE id=?", (session.get("school_id"),)).fetchone()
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
    schools = con.execute("SELECT * FROM schools ORDER BY created_at DESC").fetchall()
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
        school = con.execute("SELECT * FROM schools WHERE access_code=? AND username=?",
                             (code, username)).fetchone()
        con.close()
        if school and school["active"] and check_password_hash(school["password_hash"], request.form.get("password","")):
            session.clear()
            session["school_id"] = school["id"]
            return redirect(url_for("school_dashboard"))
        flash("Login failed. Check your access code, username and password, or call " + " / ".join(c["display"] for c in CONTACTS) + ".", "error")
    return render_template("school_login.html")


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
    latest = con.execute("SELECT * FROM students WHERE school_id=? ORDER BY full_name LIMIT 8", (school["id"],)).fetchall()
    con.close()
    return render_template("school_dashboard.html", school=school, students=students, marks=marks, latest=latest)

@app.route("/school/profile", methods=["GET", "POST"])
@school_required
def school_profile():
    school = current_school()
    if request.method == "POST":
        con = db()
        con.execute("""UPDATE schools SET name=?,motto=?,address=?,phone=?,email=?,logo_url=?
                       WHERE id=?""",
                    (request.form.get("name","").strip(), request.form.get("motto","").strip(),
                     request.form.get("address","").strip(), request.form.get("phone","").strip(),
                     request.form.get("email","").strip(), request.form.get("logo_url","").strip(),
                     school["id"]))
        con.commit()
        con.close()
        flash("School profile updated.", "success")
        return redirect(url_for("school_profile"))
    return render_template("school_profile.html", school=school)

@app.route("/school/students", methods=["GET", "POST"])
@school_required
def students_page():
    school = current_school()
    con = db()
    if request.method == "POST":
        try:
            con.execute("""INSERT INTO students(school_id,admission_no,full_name,gender,level,class_name,stream,date_of_birth)
                           VALUES(?,?,?,?,?,?,?,?)""",
                        (school["id"], request.form.get("admission_no","").strip(),
                         request.form.get("full_name","").strip(), request.form.get("gender",""),
                         request.form.get("level",""), request.form.get("class_name","").strip(),
                         request.form.get("stream","").strip(), request.form.get("date_of_birth","")))
            con.commit()
            flash("Student added successfully.", "success")
        except sqlite3.IntegrityError:
            flash("Admission number already exists in this school, or required details are missing.", "error")
        con.close()
        return redirect(url_for("students_page"))
    rows = con.execute("SELECT * FROM students WHERE school_id=? ORDER BY class_name,full_name", (school["id"],)).fetchall()
    con.close()
    return render_template("students.html", students=rows)

@app.route("/school/marks", methods=["GET", "POST"])
@school_required
def marks_page():
    school = current_school()
    con = db()
    if request.method == "POST":
        try:
            student_id = int(request.form.get("student_id"))
            student = con.execute("SELECT id FROM students WHERE id=? AND school_id=?",
                                  (student_id, school["id"])).fetchone()
            score = float(request.form.get("score"))
            maximum = float(request.form.get("max_score") or 100)
            if not student or maximum <= 0 or score < 0 or score > maximum:
                raise ValueError()
            con.execute("""INSERT INTO marks(school_id,student_id,academic_year,term,subject,score,max_score,teacher_comment)
                           VALUES(?,?,?,?,?,?,?,?)
                           ON CONFLICT(student_id,academic_year,term,subject) DO UPDATE SET
                           score=excluded.score,max_score=excluded.max_score,teacher_comment=excluded.teacher_comment""",
                        (school["id"], student_id, request.form.get("academic_year","").strip(),
                         request.form.get("term","").strip(), request.form.get("subject","").strip(),
                         score, maximum, request.form.get("teacher_comment","").strip()))
            con.commit()
            flash("Assessment saved.", "success")
        except (ValueError, TypeError):
            flash("Check the student, score and maximum score.", "error")
        con.close()
        return redirect(url_for("marks_page"))
    students = con.execute("SELECT * FROM students WHERE school_id=? ORDER BY class_name,full_name", (school["id"],)).fetchall()
    rows = con.execute("""SELECT m.*,s.full_name,s.admission_no FROM marks m
                          JOIN students s ON s.id=m.student_id
                          WHERE m.school_id=? ORDER BY m.id DESC LIMIT 50""", (school["id"],)).fetchall()
    con.close()
    return render_template("marks.html", students=students, marks=rows)

@app.route("/school/reports")
@school_required
def reports_page():
    school = current_school()
    con = db()
    students = con.execute("SELECT * FROM students WHERE school_id=? ORDER BY class_name,full_name", (school["id"],)).fetchall()
    con.close()
    return render_template("reports.html", students=students)

@app.route("/school/report/<int:student_id>")
@school_required
def report_card(student_id):
    school = current_school()
    year = request.args.get("year", str(datetime.now().year))
    term = request.args.get("term", "Term 1")
    con = db()
    student = con.execute("SELECT * FROM students WHERE id=? AND school_id=?",
                          (student_id, school["id"])).fetchone()
    if not student:
        con.close()
        abort(404)
    marks = con.execute("""SELECT * FROM marks WHERE school_id=? AND student_id=?
                           AND academic_year=? AND term=? ORDER BY subject""",
                        (school["id"], student_id, year, term)).fetchall()
    con.close()
    assessed = []
    for m in marks:
        percent = (m["score"] / m["max_score"] * 100) if m["max_score"] else 0
        grade, descriptor = grade_for(school["id"], student["level"], percent)
        assessed.append({"subject":m["subject"], "score":m["score"], "max_score":m["max_score"],
                         "percent":round(percent,1), "grade":grade, "descriptor":descriptor,
                         "comment":m["teacher_comment"]})
    average = round(sum(x["percent"] for x in assessed)/len(assessed),1) if assessed else 0
    overall_grade, overall_descriptor = grade_for(school["id"], student["level"], average)
    return render_template("report.html", school=school, student=student, marks=assessed,
                           year=year, term=term, average=average,
                           overall_grade=overall_grade, overall_descriptor=overall_descriptor)

@app.route("/school/grading", methods=["GET", "POST"])
@school_required
def grading_page():
    school = current_school()
    levels = ["Nursery", "Primary", "Lower Secondary", "Upper Secondary"]
    con = db()
    if request.method == "POST":
        level = request.form.get("level")
        raw = request.form.get("bands","")
        parsed = []
        try:
            for line in raw.splitlines():
                if not line.strip(): continue
                parts = [p.strip() for p in line.split("|")]
                if len(parts) != 3: raise ValueError()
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
    con.close()
    return render_template("grading.html", levels=levels)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
