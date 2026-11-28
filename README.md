# BUSAGWA SMART SCHOOL REPORTS

A multi-school Flask starter application for Ugandan schools.

## Features
- Super Admin login
- Create schools and generate unique access codes
- School login using access code + password
- Separate school records
- School profile and branding (name, motto, contacts)
- Student register
- Subject marks entry
- Configurable illustrative grading bands
- Printable individual report cards

## Important curriculum note
The included grade bands are demonstration defaults, NOT a claim of official NCDC/UNEB grading rules. Confirm the applicable assessment framework for each level and configure the bands under the school's grading settings before using official reports. Nursery uses descriptive observations; primary and secondary assessment requirements can differ by class, subject and current guidance.

## Run locally
1. Install Python 3.10 or newer.
2. Create a virtual environment.
3. Install dependencies: `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and change all secrets.
5. Run: `python app.py`
6. Open `http://127.0.0.1:5000`

On first run, the Super Admin account is created from `ADMIN_USERNAME` and `ADMIN_PASSWORD`.

## Create a school
1. Sign in at `/admin/login`.
2. Choose **Create school**.
3. Enter school details, a school administrator username and password.
4. The app generates a unique access code. Copy it and give it to that school securely.
5. The school signs in at `/school/login` using its access code and administrator password.

## Production checklist
- Set a strong `SECRET_KEY` and administrator password in environment variables.
- Use HTTPS.
- Use PostgreSQL for a larger deployment.
- Back up the database regularly.
- Restrict server access and keep dependencies updated.
- Do not publish or share access codes publicly.
- Add school consent, privacy notices, retention rules and authorized staff accounts before real student data is entered.

This is a functional starter, not a certified national student information system.
