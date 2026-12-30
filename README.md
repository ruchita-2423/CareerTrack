# CareerTrack — Student Placement & Internship Management System

A full-stack student placement portal built with Python, Flask, SQLite, HTML and CSS.

## Features
- Student registration and login with hashed passwords
- Browse and search internships and entry-level job opportunities
- Apply to opportunities (duplicate applications are prevented)
- Personal dashboard with application counts and status
- Resume upload, private viewing, download, replacement and deletion
- Resume analysis with an explicitly estimated score, skills, education, projects, certifications, feedback and recommendations
- Resume-to-opportunity skill matching and analysis history
- Responsive layout for mobile and desktop

Resume analysis uses selectable PDF text and transparent local heuristics; it does not call an AI service or claim to be an actual ATS result. Image-only/scanned resumes are not analyzed.

## Requirements
- Python 3.9 or newer
- pip

## Run locally

1. Open the repository folder in a terminal.
2. Create and activate a virtual environment (recommended).

### Windows
```bash
py -m venv venv
venv\Scripts\activate
```

### macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Configure a secret key (recommended):
```bash
# macOS / Linux
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
```
On Windows PowerShell, use `$env:SECRET_KEY = "<a long random value>"`.

5. Start the app:
```bash
python app.py
```

6. Open `http://127.0.0.1:5000` and register an account. The sample opportunities are inserted automatically.

PDF files must be text-based, no larger than 5 MB, and contain at most 100 pages. Uploaded PDFs are kept outside the static web directory with randomized file names; downloads and previews require the owning user to be signed in.

## Configuration
- `SECRET_KEY`: Flask session signing key. Always set a unique, random value outside local development.
- `DATABASE_PATH`: SQLite file path; defaults to `/tmp/placement_portal.db` to preserve the existing app behavior.
- `RESUME_UPLOAD_FOLDER`: private resume storage path; defaults to `instance/private_resumes`.

## Deploying on Render
1. Create a Python Web Service for this repository.
2. Use build command `pip install -r requirements.txt` and start command `gunicorn app:app`.
3. Set a secure `SECRET_KEY` environment variable.
4. Attach a persistent disk and set both `DATABASE_PATH` and `RESUME_UPLOAD_FOLDER` to locations on that disk. The default Render filesystem is ephemeral; without persistent storage, the SQLite database and uploaded files can be lost when an instance restarts or redeploys.
5. For multiple web instances, replace the local SQLite/file storage approach with shared persistent services before scaling horizontally.

## Project structure
```text
CareerTrack/
├── app.py
├── requirements.txt
├── README.md
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── register.html
│   ├── login.html
│   ├── opportunities.html
│   ├── dashboard.html
│   └── 404.html
└── static/
    └── style.css
```

The SQLite database and resume-analysis tables are initialized automatically at startup; existing users, opportunities and applications are preserved.

## Resume description
**CareerTrack — Student Placement & Internship Management System**
- Developed a responsive web application to help students discover internships and entry-level job opportunities.
- Implemented user authentication, opportunity search, application submission and application tracking.
- Added private resume upload and management, heuristic resume feedback, and job-skill matching.

**Technologies:** Python, Flask, SQLite, HTML, CSS
