# QA Evaluation Tracker

A web system that helps school quality assurance teams record evaluations on screen, produce the report automatically, and follow every recommendation until someone has checked that it was done.

It is my capstone project for the **Master of Information Technology (ICT and Information Management)** at **Iconic Open University**. The Zamfara State Education Quality Assurance Authority is the case study, and the system follows its Whole School Evaluation instrument (Forms 01 to 05).

**Built with:** Python, Django, SQLite, Bootstrap, ReportLab · **Tested with:** 103 automated tests · **Roles:** lead evaluator, evaluator, QA Reader, supervisor, school head, administrator

## Screenshots

| | |
| --- | --- |
| ![Sign in](docs/screenshots/1-sign-in.png) | ![Lead evaluator dashboard](docs/screenshots/2-lead-evaluator-dashboard.png) |
| ![Form 03 with the suggested grade](docs/screenshots/3-form-03-suggested-grade.png) | ![Updating a recommendation with evidence](docs/screenshots/4-recommendation-update.png) |

![State summary](docs/screenshots/5-state-summary.png)

## What it does
Evaluators fill the Authority's forms on a laptop or phone, and the system suggests a grade from their ratings. A QA Reader approves the report, and a PDF is produced in the Handbook format. Each recommendation has an owner, a due date and a status, and a school head can attach evidence as the work progresses. Overdue items are flagged automatically, and every important action is written to an audit log. Each role sees only its own work.

## Try it
```
py -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```
Then open `http://127.0.0.1:8000/` and sign in with `lead1`, `evaluator1`, `reader1`, `supervisor1` or `head1`. Their shared demo password is `Demo@12345`. All schools and people are dummy data. On Mac or Linux use `python3` and `source venv/bin/activate`. To run the tests: `python manage.py test`.

## Hosting
For the user test, the system was put online on a free PythonAnywhere account, with WhiteNoise serving the page styles. A live site needs three settings read from the environment, so that no secret is written in the code: `QA_SECRET_KEY`, `QA_DEBUG=0` and `QA_ALLOWED_HOSTS`. See `.env.example` for the names. The database, uploaded files and tester accounts are kept out of this repository.

## Limits
This is an academic prototype. It needs an internet connection, uses SQLite and free hosting (available on Pythonanywhere until 21st December 2026), and evidence upload is basic (no photo preview yet). Twelve colleagues tested it once, with a mean usability score of 61.0 out of 100, so the result describes this setting only. It is not an official release of the Authority and is not ready to hold real school records.

## Author
**Munira Mahdi Abubakar** · [LinkedIn](https://www.linkedin.com/in/munira-abubakar-6575b6282?utm_source=share_via&utm_content=profile&utm_medium=member_android)
