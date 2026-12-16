"""Load the seven Aspects and a small set of DUMMY data for demonstration and testing.

Run:  python manage.py seed_demo
All schools and people below are invented. Do not enter real learner data."""
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand

from tracker.models import (ASPECTS, Aspect, AspectGrade, Evaluation, FollowThrough, Profile, Recommendation, School)

User = get_user_model()
PASSWORD = "Demo@12345"


def make_user(username, first, last, role, school=None, staff=False):
    u, created = User.objects.get_or_create(username=username, defaults={
        "first_name": first, "last_name": last, "is_staff": staff, "is_superuser": staff})
    if created:
        u.set_password(PASSWORD)
        u.save()
    Profile.objects.update_or_create(user=u, defaults={"role": role, "school": school})
    return u


class Command(BaseCommand):
    help = "Load the seven Aspects and dummy demonstration data"

    def add_demo_form_content(self, ev):
        """Fill the demo evaluation's indicator ratings, Aspect boxes and two sample lessons."""
        from tracker import services
        from tracker.models import IndicatorRating, LessonIndicator, LessonObservation
        services.ensure_rows(ev)
        grades = {g.aspect_id: g.grade for g in ev.grades.all()}
        for i, r in enumerate(IndicatorRating.objects.filter(evaluation=ev).select_related("indicator")):
            base = grades[r.indicator.aspect_id]
            r.rating = min(5, max(1, base + (1 if i % 5 == 0 else 0) - (1 if i % 7 == 0 else 0)))
            r.save(update_fields=["rating"])
        for g in ev.grades.all():
            g.strengths = "Demo strengths noted for this Aspect."
            g.areas_for_improvement = "Demo areas for improvement noted for this Aspect."
            g.follow_up_actions = "Demo follow-up actions for this Aspect."
            g.save()
        # Form 02: most records available, some not up to date
        for k, check in enumerate(ev.record_checks.all()):
            check.available = k % 6 != 0
            check.up_to_date = (k % 4 != 0) if check.available else None
            check.remark = "" if check.available and check.up_to_date else "Demo remark: to be completed by the school."
            check.save()
        ev.records_observation = "Demo observation: most statutory records are kept; some are not up to date."
        ev.records_recommendation = "Demo recommendation: update the registers every week."
        # Form 04: demo enrolment for the JSS classes and a few staff rows
        for row in ev.enrolment.filter(level="secondary", class_name__in=["JSS 1", "JSS 2", "JSS 3"]):
            row.enrolled_male, row.enrolled_female, row.attended_male, row.attended_female = 40, 38, 35, 33
            row.save()
        for row in ev.staff.filter(level="secondary"):
            row.enrolled_male, row.enrolled_female, row.attended_male, row.attended_female = (
                (8, 6, 8, 5) if row.category.startswith("Permanent") else (2, 1, 2, 1))
            row.save()
        ev.enrolment_comments = "Demo comment: attendance is lower than enrolment in every class."
        ev.save()
        samples = [("Demo Teacher A", "JSS 2", "Basic Science", 2), ("Demo Teacher B", "SS 1", "English Language", 3)]
        for number, (teacher, class_name, subject, base) in enumerate(samples, start=1):
            obs = LessonObservation.objects.create(
                evaluation=ev, observation_no=number, teacher_name=teacher, class_name=class_name, subject=subject,
                topic="Demo topic", gender="F", summary="Demo lesson summary.", observed_on=ev.visit_date)
            # every third indicator is one grade weaker, so the lesson average is not a flat number
            posted = {f"les_{ind.pk}": min(5, base + (1 if k % 3 == 0 else 0))
                      for k, ind in enumerate(LessonIndicator.objects.all())}
            services.save_lesson(obs, posted)

    def handle(self, *args, **opts):
        # MODULARIZATION: the form content is loaded by its own command, so demo data and real instrument
        # data are kept separate.
        call_command("load_instruments", verbosity=0)

        s1, _ = School.objects.get_or_create(name="Demo Model Secondary School, Gusau", defaults={"lga": "Gusau", "head_name": "Mr A. Demo"})
        s2, _ = School.objects.get_or_create(name="Demo Day Secondary School, Kaura Namoda", defaults={"lga": "Kaura Namoda", "head_name": "Mrs B. Demo"})
        s3, _ = School.objects.get_or_create(name="Demo Girls Secondary School, Talata Mafara", defaults={"lga": "Talata Mafara", "head_name": "Mrs C. Demo"})

        make_user("Admin_Munira_AM", "Munira", "", Profile.ADMIN, staff=True)
        lead = make_user("lead1", "Lead", "Evaluator", Profile.LEAD)
        ev1 = make_user("evaluator1", "First", "Evaluator", Profile.EVALUATOR)
        make_user("evaluator2", "Second", "Evaluator", Profile.EVALUATOR)
        make_user("evaluator3", "Third", "Evaluator", Profile.EVALUATOR)
        make_user("reader1", "Quality", "Reader", Profile.READER)
        make_user("supervisor1", "Senior", "Supervisor", Profile.SUPERVISOR)
        make_user("head1", "Head", "OfSchoolOne", Profile.HEAD, school=s1)
        make_user("head2", "Head", "OfSchoolTwo", Profile.HEAD, school=s2)

        if not Evaluation.objects.exists():
            ev = Evaluation.objects.create(school=s1, visit_date=date.today() - timedelta(days=40), lead_evaluator=lead,
                                           overall_grade=3, status=Evaluation.APPROVED,
                                           summary="Demo evaluation. Teaching is satisfactory; the learning environment and record keeping need improvement.")
            ev.team.add(ev1)
            for a, g in zip(Aspect.objects.all(), [3, 3, 2, 3, 3, 4, 3]):
                AspectGrade.objects.create(evaluation=ev, aspect=a, grade=g, evidence="Demo evidence note for this Aspect.")
            asp = Aspect.objects.get(number=6)
            Recommendation.objects.create(evaluation=ev, aspect=asp, action_required="Repair broken classroom windows and doors in Block B.",
                                          owner="School head and SBMC", due_date=date.today() - timedelta(days=5))
            Recommendation.objects.create(evaluation=ev, aspect=Aspect.objects.get(number=7), action_required="Prepare and submit a school improvement plan.",
                                          owner="School head", due_date=date.today() + timedelta(days=30), status=Recommendation.IN_PROGRESS)
            Recommendation.objects.create(evaluation=ev, aspect=Aspect.objects.get(number=5), action_required="Set up a first aid box and train two staff.",
                                          owner="Vice principal", due_date=date.today() + timedelta(days=20), status=Recommendation.RESOLVED)
            FollowThrough.objects.create(evaluation=ev, planned_date=ev.visit_date + timedelta(days=183))
            self.add_demo_form_content(ev)
        self.stdout.write(self.style.SUCCESS(f"Demo data loaded. All demo accounts use the password: {PASSWORD}"))
        self.stdout.write("Accounts: Admin_Munira_AM, lead1, evaluator1, evaluator2, evaluator3, reader1, supervisor1, head1, head2")
