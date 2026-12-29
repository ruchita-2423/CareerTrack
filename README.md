# CareerTrack — Student Placement & Internship Management System

A beginner-friendly full-stack web application built with Python, Flask, SQLite, HTML and CSS.

## Features
- Student registration and login (passwords are securely hashed)
- Browse and search internship/job opportunities
- Apply to an opportunity (duplicate applications are prevented)
- Personal dashboard with application counts and status
- Responsive layout for mobile and desktop
- SQLite database created automatically with sample opportunities

## Requirements
- Python 3.9 or newer
- pip

## Run locally

1. Extract the ZIP and open the `student_placement_portal` folder in VS Code.
2. Open a terminal in that folder.
3. Create and activate a virtual environment (recommended).

### Windows
```bash
py -m venv venv
venv\Scripts\activate
```

### macOS
```bash
python3 -m venv venv
source venv/bin/activate
```

4. Install dependencies:
```bash
pip install -r requirements.txt
```

5. Start the app:
```bash
python app.py
```

6. Open this address in your browser:
`http://127.0.0.1:5000`

Register a new student account to test the app. Sample opportunities are inserted automatically.

## Project structure
```text
student_placement_portal/
├── app.py
├── requirements.txt
├── README.md
├── placement_portal.db   # generated automatically on first run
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

## Important before deployment
This is an academic/demo project. Before deploying publicly, set a strong random `app.secret_key`, turn off Flask debug mode, add CSRF protection, validate email addresses, and use HTTPS. The sample opportunities are demo data, not live job listings.

## Resume description
**CareerTrack — Student Placement & Internship Management System**
- Developed a responsive web application to help students discover internships and entry-level job opportunities.
- Implemented user authentication, opportunity search, application submission and application tracking.
- Designed a dashboard to summarize application progress using a relational SQLite database.

**Technologies:** Python, Flask, SQLite, HTML, CSS
