from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import sqlite3
from pathlib import Path

app = Flask(__name__)
app.secret_key = "change-this-secret-key-before-deployment"
DB_PATH = Path(__file__).with_name("placement_portal.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS opportunities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company TEXT NOT NULL,
            role TEXT NOT NULL,
            location TEXT NOT NULL,
            job_type TEXT NOT NULL,
            description TEXT NOT NULL,
            deadline TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            opportunity_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'Applied',
            applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, opportunity_id),
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(opportunity_id) REFERENCES opportunities(id) ON DELETE CASCADE
        );
        """)
        count = db.execute("SELECT COUNT(*) FROM opportunities").fetchone()[0]
        if count == 0:
            db.executemany("""
                INSERT INTO opportunities(company, role, location, job_type, description, deadline)
                VALUES (?, ?, ?, ?, ?, ?)
            """, [
                ("TechNova Solutions", "Python Developer Intern", "Nagpur / Hybrid", "Internship",
                 "Work on Python applications, APIs, debugging and basic database tasks.", "2027-02-15"),
                ("BrightPath Analytics", "Data Analyst Trainee", "Remote", "Full-time",
                 "Assist with data cleaning, spreadsheet analysis, dashboards and reporting.", "2027-02-20"),
                ("PixelCraft Digital", "Frontend Developer Intern", "Pune", "Internship",
                 "Build responsive web pages using HTML, CSS and JavaScript.", "2027-03-01"),
                ("CloudSpring Systems", "Graduate Software Trainee", "Bengaluru", "Full-time",
                 "Learn software development practices and contribute to team projects.", "2027-03-10")
            ])
init_db()
def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

@app.route("/")
def index():
    with get_db() as db:
        opportunities = db.execute("SELECT * FROM opportunities ORDER BY deadline LIMIT 3").fetchall()
    return render_template("index.html", opportunities=opportunities)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 6:
            flash("Enter your name, a valid email and a password of at least 6 characters.", "danger")
            return render_template("register.html")
        try:
            with get_db() as db:
                db.execute("INSERT INTO users(name,email,password_hash) VALUES(?,?,?)",
                           (name, email, generate_password_hash(password)))
            flash("Account created. You can now log in.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("That email is already registered.", "danger")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with get_db() as db:
            user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for("dashboard"))
        flash("Incorrect email or password.", "danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))

@app.route("/opportunities")
def opportunities():
    search = request.args.get("q", "").strip()
    with get_db() as db:
        if search:
            rows = db.execute("""
                SELECT * FROM opportunities
                WHERE company LIKE ? OR role LIKE ? OR location LIKE ?
                ORDER BY deadline
            """, (f"%{search}%", f"%{search}%", f"%{search}%")).fetchall()
        else:
            rows = db.execute("SELECT * FROM opportunities ORDER BY deadline").fetchall()
    return render_template("opportunities.html", opportunities=rows, search=search)

@app.route("/apply/<int:opportunity_id>", methods=["POST"])
@login_required
def apply(opportunity_id):
    try:
        with get_db() as db:
            db.execute("INSERT INTO applications(user_id, opportunity_id) VALUES(?,?)",
                       (session["user_id"], opportunity_id))
        flash("Application submitted successfully.", "success")
    except sqlite3.IntegrityError:
        flash("You have already applied for this opportunity.", "warning")
    return redirect(url_for("dashboard"))

@app.route("/dashboard")
@login_required
def dashboard():
    with get_db() as db:
        applications = db.execute("""
            SELECT a.id, a.status, a.applied_at, o.company, o.role, o.location, o.deadline
            FROM applications a
            JOIN opportunities o ON o.id = a.opportunity_id
            WHERE a.user_id = ?
            ORDER BY a.applied_at DESC
        """, (session["user_id"],)).fetchall()
        total = len(applications)
        selected = sum(1 for a in applications if a["status"] == "Selected")
        pending = sum(1 for a in applications if a["status"] == "Applied")
    return render_template("dashboard.html", applications=applications,
                           total=total, selected=selected, pending=pending)

@app.errorhandler(404)
def not_found(_):
    return render_template("404.html"), 404

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
