import io
import json
import os
import re
import sqlite3
import uuid
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from werkzeug.exceptions import RequestEntityTooLarge
from functools import wraps
from pathlib import Path

from flask import Flask, abort, flash, redirect, render_template, request, send_file, session, url_for
from pypdf import PdfReader
from pypdf.errors import PdfReadError

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key-before-deployment")
DB_PATH = Path(os.environ.get("DATABASE_PATH", "/tmp/placement_portal.db"))
MAX_RESUME_SIZE = 5 * 1024 * 1024
app.config["MAX_CONTENT_LENGTH"] = MAX_RESUME_SIZE + 64 * 1024
app.config["RESUME_UPLOAD_FOLDER"] = os.environ.get(
    "RESUME_UPLOAD_FOLDER", str(Path(app.instance_path) / "private_resumes")
)

SKILL_CATALOG = {
    "technical": [
        "Python", "Java", "JavaScript", "TypeScript", "C++", "C#", "SQL", "HTML",
        "CSS", "Flask", "Django", "React", "Node.js", "REST API", "Git", "Linux",
        "Excel", "Power BI", "Tableau", "Machine Learning", "Data Analysis",
        "Data Visualization", "Pandas", "NumPy", "AWS", "Azure", "Docker",
        "Kubernetes", "PostgreSQL", "MySQL", "MongoDB", "Figma", "Testing",
    ],
    "soft": [
        "Communication", "Leadership", "Teamwork", "Problem Solving", "Adaptability",
        "Time Management", "Critical Thinking", "Collaboration", "Creativity",
        "Attention to Detail", "Organization",
    ],
}
SECTION_NAMES = {
    "education": {"education", "academic background"},
    "projects": {"projects", "personal projects", "academic projects"},
    "certifications": {"certifications", "certificates", "licenses"},
}


def get_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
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
        CREATE TABLE IF NOT EXISTS resumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE,
            stored_name TEXT NOT NULL,
            original_name TEXT NOT NULL,
            file_size INTEGER NOT NULL,
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS resume_analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            resume_id INTEGER NOT NULL,
            analysis_type TEXT NOT NULL,
            opportunity_id INTEGER,
            opportunity_title TEXT,
            score INTEGER,
            results_json TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(opportunity_id) REFERENCES opportunities(id) ON DELETE SET NULL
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


def detect_skills(text):
    found = {}
    for category, skills in SKILL_CATALOG.items():
        found[category] = [
            skill for skill in skills
            if re.search(r"(?<!\w)" + re.escape(skill) + r"(?!\w)", text, re.IGNORECASE)
        ]
    return found


def _resume_sections(text):
    sections = {name: [] for name in SECTION_NAMES}
    current = None
    for raw_line in text.splitlines():
        line = raw_line.strip(" \t•*-")
        if not line:
            continue
        heading = re.sub(r"[:\s]+$", "", line).lower()
        matched = next((name for name, headings in SECTION_NAMES.items() if heading in headings), None)
        if matched:
            current = matched
        elif re.fullmatch(r"[a-z][a-z /&-]{1,29}", heading) and heading in {
            "experience", "work experience", "professional experience", "skills",
            "technical skills", "summary", "profile", "contact",
        }:
            current = None
        elif current:
            sections[current].append(line)
    return sections


def analyze_resume(text, opportunity_text=""):
    normalized = re.sub(r"\s+", " ", text).strip()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    lower = normalized.lower()
    detected = detect_skills(normalized)
    sections = _resume_sections(text)
    education_lines = list(dict.fromkeys(sections["education"] + [
        line for line in lines
        if re.search(r"\b(university|college|bachelor|master|b\.?tech|m\.?tech|degree|diploma|education|gpa|cgpa)\b", line, re.I)
    ]))
    projects = sections["projects"]
    certifications = sections["certifications"]
    has_email = bool(re.search(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", normalized))
    has_phone = bool(re.search(r"(?:\+?\d[\d\s().-]{7,}\d)", normalized))
    has_experience = bool(re.search(r"\b(experience|employment|internship|work history)\b", lower))
    has_impact = bool(re.search(r"\b\d+(?:\.\d+)?%|\b\d+\+?\s*(?:users|clients|records|projects|hours|teams)\b", lower))
    has_sections = bool(re.search(r"\b(education|experience|skills|projects|certifications)\b", lower))
    word_count = len(re.findall(r"\b[\w'-]+\b", normalized))
    score = (
        min(word_count / 250, 1) * 10
        + (10 if has_email else 0)
        + (5 if has_phone else 0)
        + min(len(detected["technical"]) / 5, 1) * 20
        + (15 if education_lines else 0)
        + (10 if has_experience else 0)
        + (10 if projects else 0)
        + (5 if certifications else 0)
        + (10 if has_sections else 0)
        + (5 if has_impact else 0)
    )
    score = round(min(score, 100))

    suggestions = []
    repeated = re.search(r"\b([A-Za-z]{3,})\s+\1\b", text, re.I)
    if repeated:
        suggestions.append(f"Review the repeated word “{repeated.group(1)}” near the start of the resume.")
    if re.search(r"\b(i|me|my|we|our)\b", text, re.I):
        suggestions.append("Use concise, action-led bullet points instead of first-person pronouns.")
    if re.search(r"\b(responsible for|duties included|hardworking|team player)\b", text, re.I):
        suggestions.append("Replace vague phrases with specific actions, tools, and measurable outcomes.")
    if sum(1 for line in lines if len(line.split()) > 30):
        suggestions.append("Shorten long lines or bullets so key achievements are easy to scan.")
    if len(lines) < 5:
        suggestions.append("Use clearly separated sections and consistent bullet formatting.")
    if not suggestions:
        suggestions.append("Proofread dates, punctuation, and verb tense; this automated check cannot verify every grammar issue.")

    strengths = []
    weaknesses = []
    recommendations = []
    if detected["technical"]:
        strengths.append(f"Shows {len(detected['technical'])} recognizable technical skill(s).")
    if projects:
        strengths.append("Includes a Projects section with examples to discuss.")
    if has_impact:
        strengths.append("Includes measurable results or quantities.")
    if not strengths:
        strengths.append("Your resume text is available for a structured review.")
    if not has_email:
        weaknesses.append("No clearly formatted email address was detected.")
        recommendations.append("Add a professional email address in the contact section.")
    if not education_lines:
        weaknesses.append("Education details were not clearly detected.")
        recommendations.append("Add your qualification, institution, and expected or completion date.")
    if not projects:
        weaknesses.append("No Projects section was detected.")
        recommendations.append("Add 1–3 relevant projects describing your contribution, tools, and outcomes.")
    if not has_impact:
        weaknesses.append("Few measurable outcomes were detected.")
        recommendations.append("Quantify impact where possible (for example, records processed, time saved, or users served).")
    if not detected["technical"]:
        weaknesses.append("No skills from the built-in skills dictionary were detected.")
        recommendations.append("List relevant tools and technologies explicitly, using terms that accurately describe your experience.")

    opportunity_skills = detect_skills(opportunity_text)
    required = list(dict.fromkeys(opportunity_skills["technical"] + opportunity_skills["soft"]))
    resume_skills = set(detected["technical"] + detected["soft"])
    recommended = [skill for skill in required if skill not in resume_skills][:8]
    return {
        "score": score,
        "score_basis": "Heuristic estimate based on text length, contact details, recognizable skills, section evidence, projects, and measurable outcomes. It is not an ATS result.",
        "skills": detected,
        "education": education_lines[:12],
        "projects": projects[:12],
        "certifications": certifications[:12],
        "recommended_skills": recommended,
        "suggestions": suggestions,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "recommendations": recommendations,
    }


def extract_pdf_text(pdf_bytes):
    if not pdf_bytes[:1024].lstrip().startswith(b"%PDF-"):
        raise ValueError("The selected file is not a valid PDF.")
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes), strict=False)
        pages = reader.pages
    except (PdfReadError, ValueError, KeyError, TypeError) as exc:
        raise ValueError("We couldn't read this PDF. Please upload a valid, non-password-protected PDF.") from exc
    if len(pages) > 100:
        raise ValueError("PDFs must contain 100 pages or fewer.")
    try:
        text = "\n".join(page.extract_text() or "" for page in pages)
    except (PdfReadError, ValueError, KeyError, TypeError) as exc:
        raise ValueError("We couldn't read this PDF. Please upload a valid, non-password-protected PDF.") from exc
    if len(text.strip()) < 40:
        raise ValueError("This PDF has too little selectable text to analyze. Please upload a text-based PDF.")
    return text


def owned_resume(user_id):
    with get_db() as db:
        resume = db.execute("SELECT * FROM resumes WHERE user_id = ?", (user_id,)).fetchone()
    return resume


def save_analysis(user_id, resume_id, analysis_type, result, opportunity_id=None, opportunity_title=None):
    with get_db() as db:
        db.execute(
            """INSERT INTO resume_analyses
               (user_id, resume_id, analysis_type, opportunity_id, opportunity_title, score, results_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_id, resume_id, analysis_type, opportunity_id, opportunity_title,
             result["score"], json.dumps(result)),
        )


def get_owned_file(resume_id):
    with get_db() as db:
        resume = db.execute(
            "SELECT * FROM resumes WHERE id = ? AND user_id = ?",
            (resume_id, session["user_id"]),
        ).fetchone()
    if not resume:
        abort(404)
    path = Path(app.config["RESUME_UPLOAD_FOLDER"]) / resume["stored_name"]
    if not path.is_file():
        abort(404)
    return resume, path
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
    user_id = session["user_id"]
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
        opportunities = db.execute("SELECT id, company, role, description FROM opportunities ORDER BY deadline").fetchall()
        analysis_rows = db.execute(
            """SELECT id, analysis_type, opportunity_title, score, results_json, created_at
               FROM resume_analyses WHERE user_id = ? ORDER BY created_at DESC, id DESC""",
            (user_id,),
        ).fetchall()
    resume = owned_resume(user_id)
    history = []
    for row in analysis_rows:
        item = dict(row)
        item["results"] = json.loads(item.pop("results_json"))
        history.append(item)
    return render_template("dashboard.html", applications=applications,
                           total=total, selected=selected, pending=pending,
                           resume=resume, opportunities=opportunities, resume_history=history)


@app.route("/resume/upload", methods=["POST"])
@login_required
def upload_resume():
    upload = request.files.get("resume")
    if not upload or not upload.filename:
        flash("Choose a PDF file to upload.", "danger")
        return redirect(url_for("dashboard"))
    original_name = secure_filename(upload.filename)
    if not original_name or not original_name.lower().endswith(".pdf"):
        flash("Resume files must use the PDF format.", "danger")
        return redirect(url_for("dashboard"))
    pdf_bytes = upload.read(MAX_RESUME_SIZE + 1)
    if len(pdf_bytes) > MAX_RESUME_SIZE:
        flash("The resume exceeds the 5 MB upload limit.", "danger")
        return redirect(url_for("dashboard"))
    try:
        extract_pdf_text(pdf_bytes)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("dashboard"))

    upload_dir = Path(app.config["RESUME_UPLOAD_FOLDER"])
    upload_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    upload_dir.chmod(0o700)
    stored_name = f"{uuid.uuid4().hex}.pdf"
    stored_path = upload_dir / stored_name
    with stored_path.open("xb") as destination:
        destination.write(pdf_bytes)
    stored_path.chmod(0o600)

    previous = owned_resume(session["user_id"])
    with get_db() as db:
        db.execute(
            """INSERT INTO resumes(user_id, stored_name, original_name, file_size)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET
                   stored_name = excluded.stored_name,
                   original_name = excluded.original_name,
                   file_size = excluded.file_size,
                   uploaded_at = CURRENT_TIMESTAMP""",
            (session["user_id"], stored_name, original_name, len(pdf_bytes)),
        )
    if previous:
        previous_path = upload_dir / previous["stored_name"]
        if previous_path != stored_path:
            previous_path.unlink(missing_ok=True)
    flash("Resume uploaded successfully.", "success")
    return redirect(url_for("dashboard"))


@app.route("/resume/<int:resume_id>/view")
@login_required
def view_resume(resume_id):
    resume, path = get_owned_file(resume_id)
    return send_file(path, mimetype="application/pdf", as_attachment=False,
                     download_name=secure_filename(resume["original_name"]) or "resume.pdf")


@app.route("/resume/<int:resume_id>/download")
@login_required
def download_resume(resume_id):
    resume, path = get_owned_file(resume_id)
    return send_file(path, mimetype="application/pdf", as_attachment=True,
                     download_name=secure_filename(resume["original_name"]) or "resume.pdf")


@app.route("/resume/delete", methods=["POST"])
@login_required
def delete_resume():
    resume = owned_resume(session["user_id"])
    if not resume:
        flash("There is no uploaded resume to delete.", "warning")
        return redirect(url_for("dashboard"))
    with get_db() as db:
        db.execute("DELETE FROM resumes WHERE id = ? AND user_id = ?",
                   (resume["id"], session["user_id"]))
    (Path(app.config["RESUME_UPLOAD_FOLDER"]) / resume["stored_name"]).unlink(missing_ok=True)
    flash("Resume deleted.", "success")
    return redirect(url_for("dashboard"))


@app.route("/resume/analyze", methods=["POST"])
@login_required
def analyze_uploaded_resume():
    resume = owned_resume(session["user_id"])
    if not resume:
        flash("Upload a resume before analyzing it.", "warning")
        return redirect(url_for("dashboard"))
    path = Path(app.config["RESUME_UPLOAD_FOLDER"]) / resume["stored_name"]
    if not path.is_file():
        flash("Your resume file is unavailable. Please upload it again.", "danger")
        return redirect(url_for("dashboard"))
    try:
        text = extract_pdf_text(path.read_bytes())
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("dashboard"))
    with get_db() as db:
        job_text = " ".join(
            f"{row['role']} {row['description']}"
            for row in db.execute("SELECT role, description FROM opportunities").fetchall()
        )
    result = analyze_resume(text, job_text)
    save_analysis(session["user_id"], resume["id"], "resume", result)
    flash("Resume analysis completed. The displayed score is an estimate, not an ATS result.", "success")
    return redirect(url_for("dashboard"))


@app.route("/resume/match", methods=["POST"])
@login_required
def match_resume_to_opportunity():
    resume = owned_resume(session["user_id"])
    if not resume:
        flash("Upload a resume before matching it to an opportunity.", "warning")
        return redirect(url_for("dashboard"))
    opportunity_id = request.form.get("opportunity_id", type=int)
    with get_db() as db:
        opportunity = db.execute(
            "SELECT * FROM opportunities WHERE id = ?", (opportunity_id,)
        ).fetchone() if opportunity_id else None
    if not opportunity:
        flash("Select a valid CareerTrack opportunity.", "danger")
        return redirect(url_for("dashboard"))
    path = Path(app.config["RESUME_UPLOAD_FOLDER"]) / resume["stored_name"]
    if not path.is_file():
        flash("Your resume file is unavailable. Please upload it again.", "danger")
        return redirect(url_for("dashboard"))
    try:
        text = extract_pdf_text(path.read_bytes())
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("dashboard"))

    detected = detect_skills(text)
    target_skills = detect_skills(f"{opportunity['role']} {opportunity['description']}")
    required = list(dict.fromkeys(target_skills["technical"] + target_skills["soft"]))
    candidate = set(detected["technical"] + detected["soft"])
    matches = [skill for skill in required if skill in candidate]
    missing = [skill for skill in required if skill not in candidate]
    match_percent = round(100 * len(matches) / len(required)) if required else None
    improvements = [
        f"Add evidence of {skill} only if it reflects your real experience; connect it to a project or result."
        for skill in missing
    ]
    if not improvements:
        improvements.append("Make the most relevant project and experience details easy to find near the top of your resume.")
    result = {
        "score": match_percent,
        "matching_skills": matches,
        "missing_skills": missing,
        "improvements": improvements,
        "requirements_found": len(required),
        "note": (
            "Percentage is the share of recognizable skills mentioned in this job description that were detected in your resume. "
            "It is not a hiring prediction."
            if required else
            "No recognizable skills were found in this opportunity description, so a meaningful percentage cannot be calculated."
        ),
    }
    save_analysis(session["user_id"], resume["id"], "job_match", result,
                  opportunity["id"], f"{opportunity['role']} — {opportunity['company']}")
    flash("Job match analysis completed.", "success")
    return redirect(url_for("dashboard"))


@app.errorhandler(RequestEntityTooLarge)
def file_too_large(_error):
    flash("The upload exceeds the 5 MB limit.", "danger")
    return redirect(url_for("dashboard"))

@app.errorhandler(404)
def not_found(_):
    return render_template("404.html"), 404

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
