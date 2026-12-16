"""Prepare a hosted demonstration for remote testers.

Run once on the hosted site, AFTER seed_demo:
    python manage.py create_testers --out tester_accounts.csv

It creates ten tester accounts (each with its own temporary password that must be changed at first sign-in),
four practice visits for them to work on, and switches the shared demo accounts off so that nobody can sign
in with the well-known demo password on a public link. Everything is fictional demonstration data."""
import csv
import secrets
from datetime import date, timedelta

from django.contrib.auth import get_user_model, password_validation
from django.core.management import call_command
from django.core.management.base import BaseCommand

from tracker import services
from tracker.models import Evaluation, Profile, School
from tracker.management.commands.seed_demo import Command as SeedCommand

User = get_user_model()
WORDS = ["Kano", "Gusau", "Zamfara", "Maru", "Tsafe", "Bungudu", "Mafara", "Namoda", "Dutsi", "Sabon", "Gari", "Rima"]
# username, first name, role, school (None, or the number of the demo school), what the tester does
ROSTER = [
    ("tester01", "Tester", Profile.LEAD, None, "Lead of practice visit A"),
    ("tester02", "Tester", Profile.LEAD, None, "Lead of practice visit B"),
    ("tester03", "Tester", Profile.EVALUATOR, None, "Team evaluator"),
    ("tester04", "Tester", Profile.EVALUATOR, None, "Team evaluator"),
    ("tester05", "Tester", Profile.EVALUATOR, None, "Team evaluator"),
    ("tester06", "Tester", Profile.EVALUATOR, None, "Team evaluator"),
    ("tester07", "Tester", Profile.HEAD, 1, "School head"),
    ("tester08", "Tester", Profile.HEAD, 1, "School head"),
    ("tester09", "Tester", Profile.SUPERVISOR, None, "Supervisor"),
    ("tester10", "Tester", Profile.READER, None, "QA Reader"),
]
SHARED_DEMO = ["lead1", "evaluator1", "evaluator2", "evaluator3", "reader1", "supervisor1", "head1", "head2"]


def temporary_password():
    while True:
        pw = f"{secrets.choice(WORDS)}-{secrets.choice(WORDS)}-{secrets.randbelow(9000) + 1000}"
        try:
            password_validation.validate_password(pw)
            return pw
        except Exception:
            continue


class Command(BaseCommand):
    help = "Create tester accounts, practice visits and close the shared demo accounts (for a hosted demo)"

    def add_arguments(self, parser):
        parser.add_argument("--out", default="tester_accounts.csv", help="where to write the usernames and temporary passwords")
        parser.add_argument("--reset", action="store_true", help="give every tester a new temporary password")
        parser.add_argument("--keep-demo", action="store_true", help="do not switch off the shared demo accounts")

    def handle(self, *args, **opts):
        call_command("seed_demo", verbosity=0)
        schools = list(School.objects.order_by("pk")[:3])
        rows = []
        # the administrator: a new temporary password, to be replaced at the first sign-in
        admin = User.objects.get(username="Admin_Munira_AM")
        pw = temporary_password()
        admin.set_password(pw)
        admin.save()
        Profile.objects.filter(user=admin).update(must_change_password=True)
        rows.append(("Admin_Munira_AM", "Administrator", pw, "Administrator (you)"))

        users = {}
        for username, first, role, school_no, task in ROSTER:
            user, created = User.objects.get_or_create(username=username, defaults={"first_name": first, "last_name": username[-2:]})
            users[username] = user
            Profile.objects.update_or_create(user=user, defaults={
                "role": role, "school": schools[school_no - 1] if school_no else None})
            if created or opts["reset"]:
                pw = temporary_password()
                user.set_password(pw)
                user.is_active = True
                user.save()
                Profile.objects.filter(user=user).update(must_change_password=True)
                rows.append((username, dict(Profile.ROLE_CHOICES)[role], pw, task))
            else:
                rows.append((username, dict(Profile.ROLE_CHOICES)[role], "(already exists, password unchanged)", task))

        self._practice_visits(users, schools)
        if not opts["keep_demo"]:
            User.objects.filter(username__in=SHARED_DEMO).update(is_active=False)

        with open(opts["out"], "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["username", "role", "temporary password", "what this person does"])
            w.writerows(rows)
        for r in rows:
            self.stdout.write("  %-16s %-26s %s" % (r[0], r[1], r[2]))
        self.stdout.write(self.style.SUCCESS(f"Written to {opts['out']}. Give each tester only their own line."))

    def _practice_visits(self, users, schools):
        """Four visits: two drafts to work on (A, B) and two already submitted for the QA Reader (one to return, one to approve)."""
        if Evaluation.objects.filter(summary__startswith="PRACTICE").exists():
            return
        seeder = SeedCommand()

        def make(school, days, lead, team, status, filled):
            ev = Evaluation.objects.create(school=school, visit_date=date.today() - timedelta(days=days), lead_evaluator=lead,
                                           overall_grade=3, status=status, summary="PRACTICE visit for testers (fictional).")
            ev.team.add(*team)
            services.start_evaluation(ev)
            if filled:
                for g, v in zip(ev.grades.order_by("aspect__number"), [3, 3, 2, 3, 4, 3, 3]):
                    g.grade = v
                    g.save()
                seeder.add_demo_form_content(ev)
            return ev

        make(schools[1], 2, users["tester01"], [users["tester03"], users["tester04"], users["tester05"]], Evaluation.DRAFT, False)
        make(schools[2], 3, users["tester02"], [users["tester04"], users["tester05"], users["tester06"]], Evaluation.DRAFT, False)
        make(schools[2], 9, users["tester02"], [users["tester03"]], Evaluation.SUBMITTED, True)
        make(schools[1], 12, users["tester01"], [users["tester04"]], Evaluation.SUBMITTED, True)
