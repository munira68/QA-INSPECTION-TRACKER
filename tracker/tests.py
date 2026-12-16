"""Automated tests. They match the test cases in Chapter Three (TC1 to TC12).
Run with:  python manage.py test"""
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from . import services
from .grading import average_to_grade
from .models import (Aspect, EnrolmentRecord, Evaluation, FollowThrough, Indicator, IndicatorRating,
                     LessonIndicator, LessonObservation, Recommendation, School, StaffRecord, StatusUpdate)

User = get_user_model()


class Base(TestCase):
    def setUp(self):
        call_command("seed_demo", verbosity=0)
        self.school = School.objects.get(name__startswith="Demo Model")
        self.other = School.objects.get(name__startswith="Demo Day")
        self.ev = Evaluation.objects.get(school=self.school)

    def login(self, name):
        self.client.login(username=name, password="Demo@12345")


class LoginAndAccess(Base):
    def test_tc1_login_valid_and_invalid(self):
        self.assertTrue(self.client.login(username="lead1", password="Demo@12345"))
        self.client.logout()
        self.assertFalse(self.client.login(username="lead1", password="wrong"))

    def test_tc2_school_head_cannot_open_other_school_report(self):
        other_ev = Evaluation.objects.create(school=self.other, lead_evaluator=User.objects.get(username="lead1"),
                                             status=Evaluation.APPROVED, overall_grade=2)
        self.login("head1")
        self.assertEqual(self.client.get(reverse("report_pdf", args=[other_ev.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("report_pdf", args=[self.ev.pk])).status_code, 200)

    def test_tc12_head_cannot_see_other_school_recommendations(self):
        other_ev = Evaluation.objects.create(school=self.other, lead_evaluator=User.objects.get(username="lead1"),
                                             status=Evaluation.APPROVED, overall_grade=2)
        r = Recommendation.objects.create(evaluation=other_ev, action_required="Other school item", owner="X",
                                          due_date=date.today() + timedelta(days=5))
        self.login("head1")
        self.assertEqual(self.client.get(reverse("recommendation_detail", args=[r.pk])).status_code, 404)

    def test_login_required(self):
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)


class FormHelpers:
    """Shared test helpers: fill in and post a complete Form 03 (REUSABILITY in the tests)."""
    def _post_full(self, ev, grade=3, **extra):
        """Post a complete Form 03: every indicator rated, every Aspect graded and described."""
        data = {"overall_grade": grade, "summary": "Test summary", "submit": "1"}
        for i in Indicator.objects.all():
            data[f"ind_{i.pk}"] = grade
        for a in Aspect.objects.all():
            data[f"grade_{a.number}"] = grade
            data[f"strengths_{a.number}"] = "Strength"
            data[f"improve_{a.number}"] = "Improve"
            data[f"follow_{a.number}"] = "Follow up"
        data.update(extra)
        self._fill_supporting_forms(ev)
        return self.client.post(reverse("evaluation_edit", args=[ev.pk]), data)

    def _fill_supporting_forms(self, ev):
        """Forms 01, 02 and 04 must have some content before submission (one lesson, all records, one class)."""
        services.ensure_rows(ev)
        if not ev.lesson_observations.exists():
            LessonObservation.objects.create(evaluation=ev, observation_no=1, teacher_name="T", class_name="JSS 1", subject="Maths")
        ev.record_checks.update(available=True, up_to_date=True)
        row = ev.enrolment.filter(class_name="JSS 1").first()
        row.enrolled_male = 10
        row.save()

    def _new_eval(self):
        self.login("lead1")
        self.client.post(reverse("evaluation_new"), {"school": self.other.pk, "visit_date": date.today().isoformat()})
        return Evaluation.objects.get(school=self.other)



class EvaluationWorkflow(FormHelpers, Base):
    def test_tc3_evaluator_records_seven_aspects_and_submits(self):
        ev = self._new_eval()
        self.assertEqual(ev.grades.count(), 7)
        self.assertEqual(ev.indicator_ratings.count(), 75)
        self._post_full(ev)
        ev.refresh_from_db()
        self.assertEqual(ev.status, Evaluation.SUBMITTED)
        self.assertTrue(all(g.grade == 3 for g in ev.grades.all()))
        self.assertTrue(all(r.rating == 3 for r in ev.indicator_ratings.all()))

    def test_submit_blocked_when_incomplete_but_work_is_kept(self):
        ev = self._new_eval()
        first = Indicator.objects.first()
        resp = self.client.post(reverse("evaluation_edit", args=[ev.pk]),
                               {"overall_grade": 3, "submit": "1", f"ind_{first.pk}": 2, "strengths_1": "Kept"})
        ev.refresh_from_db()
        self.assertEqual(ev.status, Evaluation.DRAFT)
        self.assertContains(resp, "cannot be submitted yet")
        self.assertEqual(ev.indicator_ratings.get(indicator=first).rating, 2)      # draft was saved
        self.assertEqual(ev.grades.get(aspect__number=1).strengths, "Kept")

    def test_external_evaluators_saved_and_replaced(self):
        ev = self._new_eval()
        self._post_full(ev, ext_name_1="Mr A", ext_org_1="SUBEB", ext_name_2="Mrs B", ext_org_2="Ministry",
                        ext_name_3="", ext_org_3="ignored")
        self.assertEqual([str(x) for x in ev.external_evaluators.all()], ["Mr A (SUBEB)", "Mrs B (Ministry)"])


class ServiceAndModelRules(Base):
    """Encapsulation and reuse: the rules can be tested without any screen."""

    def _bare_evaluation(self):
        """An evaluation with no indicator rows at all, like one made before the new forms existed."""
        return Evaluation.objects.create(school=self.other, lead_evaluator=User.objects.get(username="lead1"))

    def test_grading_average_rounds_to_nearest_grade(self):
        self.assertEqual(average_to_grade([1, 2]), 2)        # 1.5 rounds up
        self.assertEqual(average_to_grade([3, 3, 4]), 3)
        self.assertEqual(average_to_grade([5, 5, None]), 5)  # blanks are ignored
        self.assertIsNone(average_to_grade([]))

    def test_ensure_rows_is_complete_and_repeatable(self):
        ev = self._bare_evaluation()
        services.ensure_rows(ev)
        services.ensure_rows(ev)                              # second call adds nothing
        self.assertEqual(ev.indicator_ratings.count(), 75)
        self.assertEqual(ev.record_checks.count(), 34)
        self.assertEqual(ev.enrolment.count(), 6)             # JSS 1 to SS 3 only (secondary schools)
        self.assertEqual(ev.staff.count(), 4)                 # 4 categories

    def test_aspect_grade_suggests_from_indicator_ratings(self):
        ev = self._bare_evaluation()
        services.ensure_rows(ev)
        grade = ev.grades.get(aspect__number=1)
        self.assertIsNone(grade.suggested_grade)              # nothing rated yet: no suggestion
        for r, v in zip(IndicatorRating.objects.filter(evaluation=ev, indicator__aspect__number=1), [3, 3, 3, 3, 3, 4, 4]):
            r.rating = v
            r.save()
        self.assertEqual(grade.suggested_grade, 3)            # average 3.29 rounds to 3
        self.assertEqual(grade.suggested_name, "Fair")

    def test_polymorphism_headcount_rows_share_totals_but_name_themselves(self):
        e = EnrolmentRecord(level="primary", class_name="Primary 1", enrolled_male=10, enrolled_female=12,
                            attended_male=8, attended_female=None)
        s = StaffRecord(level="primary", category="Permanent teaching staff", enrolled_male=2, enrolled_female=3)
        self.assertEqual((e.enrolled_total, e.attended_total, e.label), (22, 8, "Primary 1"))
        self.assertEqual((s.enrolled_total, s.label, s.is_permanent_teacher), (5, "Permanent teaching staff", True))

    def test_old_evaluation_is_upgraded_when_opened(self):
        self.login("lead1")
        ev = self._bare_evaluation()
        self.assertEqual(ev.indicator_ratings.count(), 0)
        self.assertEqual(self.client.get(reverse("evaluation_detail", args=[ev.pk])).status_code, 200)
        self.assertEqual(ev.indicator_ratings.count(), 75)


class ReportAndReview(FormHelpers, Base):
    def test_tc4_pdf_report_generated(self):
        self.login("lead1")
        resp = self.client.get(reverse("report_pdf", args=[self.ev.pk]))
        self.assertEqual(resp["Content-Type"], "application/pdf")
        self.assertTrue(resp.content.startswith(b"%PDF"))

    def test_tc5_reader_returns_with_comment_and_tc_approve_creates_follow_through(self):
        self.login("lead1")
        self.client.post(reverse("evaluation_new"), {"school": self.other.pk, "visit_date": date.today().isoformat()})
        ev = Evaluation.objects.get(school=self.other)
        self._post_full(ev, grade=4)
        self.client.logout()
        self.login("reader1")
        self.client.post(reverse("evaluation_review", args=[ev.pk]), {"decision": "return", "comment": "Add evidence"})
        ev.refresh_from_db()
        self.assertEqual(ev.status, Evaluation.RETURNED)
        self.assertEqual(ev.reviewer_comment, "Add evidence")
        ev.status = Evaluation.SUBMITTED
        ev.save()
        self.client.post(reverse("evaluation_review", args=[ev.pk]), {"decision": "approve"})
        ev.refresh_from_db()
        self.assertEqual(ev.status, Evaluation.APPROVED)
        self.assertTrue(FollowThrough.objects.filter(evaluation=ev).exists())

    def test_evaluator_cannot_edit_after_approval(self):
        self.login("lead1")
        self.assertEqual(self.client.get(reverse("evaluation_edit", args=[self.ev.pk])).status_code, 403)

    def test_school_head_cannot_review(self):
        self.login("head1")
        self.assertEqual(self.client.post(reverse("evaluation_review", args=[self.ev.pk]), {"decision": "approve"}).status_code, 403)


class LessonObservationWorkflow(FormHelpers, Base):
    """Form 01: lesson observations."""

    def _lesson_post(self, rating=2, **extra):
        data = {"teacher_name": "Mr Test", "class_name": "JSS 1", "subject": "Mathematics", "gender": "M",
                "observed_on": date.today().isoformat()}
        for ind in LessonIndicator.objects.all():
            data[f"les_{ind.pk}"] = rating
        data.update(extra)
        return data

    def test_adding_a_lesson_stores_35_ratings_and_numbers_lessons_in_order(self):
        ev = self._new_eval()
        url = reverse("lesson_new", args=[ev.pk])
        self.assertRedirects(self.client.post(url, self._lesson_post(rating=2)), reverse("lesson_list", args=[ev.pk]))
        self.client.post(url, self._lesson_post(rating=4, teacher_name="Mrs Two"))
        first, second = ev.lesson_observations.order_by("observation_no")
        self.assertEqual((first.observation_no, second.observation_no), (1, 2))
        self.assertEqual(first.ratings.count(), 35)
        self.assertEqual((first.overall_grade, first.overall_name, second.overall_grade), (2, "Good", 4))

    def test_lesson_average_feeds_the_aspect_3_hint(self):
        ev = self._new_eval()
        self.client.post(reverse("lesson_new", args=[ev.pk]), self._lesson_post(rating=2))
        self.client.post(reverse("lesson_new", args=[ev.pk]), self._lesson_post(rating=4))
        hint = services.lesson_hint(ev)
        self.assertEqual((hint["lessons"], hint["average"], hint["grade"]), (2, 3.0, 3))
        page = self.client.get(reverse("evaluation_edit", args=[ev.pk]))
        self.assertContains(page, "Hint from Form 01")
        block3 = [b for b in services.aspect_blocks(ev) if b["grade"].aspect.number == 3][0]
        self.assertIsNotNone(block3["lesson_hint"])

    def test_time_stopped_must_be_after_time_started(self):
        ev = self._new_eval()
        resp = self.client.post(reverse("lesson_new", args=[ev.pk]),
                               self._lesson_post(time_started="10:00", time_stopped="09:00"))
        self.assertContains(resp, "must be after the time started")
        self.assertEqual(ev.lesson_observations.count(), 0)

    def test_lesson_can_be_edited_and_deleted_only_by_post(self):
        ev = self._new_eval()
        self.client.post(reverse("lesson_new", args=[ev.pk]), self._lesson_post(rating=2))
        obs = ev.lesson_observations.get()
        self.client.post(reverse("lesson_edit", args=[ev.pk, obs.pk]), self._lesson_post(rating=5, teacher_name="Changed"))
        obs.refresh_from_db()
        self.assertEqual((obs.teacher_name, obs.overall_grade, obs.observation_no), ("Changed", 5, 1))
        self.assertEqual(self.client.get(reverse("lesson_delete", args=[obs.pk])).status_code, 403)
        self.client.post(reverse("lesson_delete", args=[obs.pk]))
        self.assertEqual(ev.lesson_observations.count(), 0)

    def test_lessons_are_locked_once_submitted_and_hidden_from_school_heads(self):
        ev = self._new_eval()
        self._post_full(ev)                                          # submit the evaluation
        self.assertEqual(self.client.get(reverse("lesson_new", args=[ev.pk])).status_code, 403)
        self.client.logout()
        self.login("reader1")
        self.assertEqual(self.client.get(reverse("lesson_list", args=[ev.pk])).status_code, 200)
        self.client.logout()
        self.login("head1")
        self.assertEqual(self.client.get(reverse("lesson_list", args=[self.ev.pk])).status_code, 403)

    def test_demo_data_has_two_sample_lessons(self):
        self.assertEqual(self.ev.lesson_observations.count(), 2)
        self.login("lead1")
        self.assertContains(self.client.get(reverse("lesson_detail", args=[self.ev.lesson_observations.first().pk])),
                            "Demo Teacher A")


class RecordsAndEnrolment(FormHelpers, Base):
    """Form 02 school records and Form 04 enrolment, attendance and staff."""

    def test_records_form_saves_answers_remarks_and_comments(self):
        ev = self._new_eval()
        url = reverse("evaluation_records", args=[ev.pk])
        check = ev.record_checks.first()
        resp = self.client.post(url, {f"rec_{check.pk}_avail": "1", f"rec_{check.pk}_upd": "0",
                                      f"rec_{check.pk}_remark": "Not updated since May", "records_observation": "Obs",
                                      "records_recommendation": "Rec"})
        self.assertRedirects(resp, url)
        check.refresh_from_db()
        ev.refresh_from_db()
        self.assertEqual((check.available, check.up_to_date, check.remark), (True, False, "Not updated since May"))
        self.assertEqual((ev.records_observation, ev.records_checked), ("Obs", 1))
        others = ev.record_checks.exclude(pk=check.pk)
        self.assertTrue(all(c.available is None for c in others))             # unanswered stays unanswered

    def test_enrolment_totals_are_calculated_by_the_row_not_the_page(self):
        ev = self._new_eval()
        row = ev.enrolment.get(class_name="SS 1")
        post = {f"enr_{row.pk}_em": "20", f"enr_{row.pk}_ef": "25", f"enr_{row.pk}_am": "18", f"enr_{row.pk}_af": "22"}
        self.client.post(reverse("evaluation_enrolment", args=[ev.pk]), post)
        row.refresh_from_db()
        self.assertEqual((row.enrolled_total, row.attended_total, ev.classes_filled), (45, 40, 1))
        groups = services.headcount_groups(ev.enrolment.all())
        primary = [g for g in groups if g["title"] == "JSS and SS"][0]
        self.assertEqual(primary["totals"], [20, 25, 45, 18, 22, 40])

    def test_one_function_saves_both_learners_and_staff(self):
        ev = self._new_eval()
        learner, staff = ev.enrolment.first(), ev.staff.get(level="secondary", category="Permanent teaching staff")
        self.client.post(reverse("evaluation_enrolment", args=[ev.pk]),
                         {f"enr_{learner.pk}_em": "5", f"stf_{staff.pk}_em": "3", f"stf_{staff.pk}_ef": "4"})
        staff.refresh_from_db()
        self.assertEqual((staff.enrolled_total, staff.label), (7, "Permanent teaching staff"))
        self.assertEqual(ev.enrolment.get(pk=learner.pk).enrolled_male, 5)

    def _enrol_url(self, ev):
        return reverse("evaluation_enrolment", args=[ev.pk])

    def test_attendance_above_enrolment_is_refused_and_nothing_is_saved(self):
        ev = self._new_eval()
        row = ev.enrolment.get(class_name="JSS 1")
        resp = self.client.post(self._enrol_url(ev), {f"enr_{row.pk}_em": "10", f"enr_{row.pk}_am": "12"}, follow=True)
        self.assertContains(resp, "male attended (12) is more than male enrolled (10)")
        row.refresh_from_db()
        self.assertIsNone(row.attended_male)
        self.assertIsNone(row.enrolled_male)

    def test_background_save_allows_half_finished_rows_but_the_save_button_does_not(self):
        ev = self._new_eval()
        row = ev.enrolment.get(class_name="JSS 1")
        data = {f"enr_{row.pk}_am": "12", "autosave": "1"}
        self.assertEqual(self.client.post(self._enrol_url(ev), data).status_code, 200)
        data["manual"] = "1"
        r = self.client.post(self._enrol_url(ev), data)
        self.assertEqual(r.status_code, 400)
        self.assertIn("more than male enrolled", " ".join(r.json()["problems"]))

    def test_headcount_accepts_only_whole_numbers_up_to_20000(self):
        ev = self._new_eval()
        row = ev.enrolment.get(class_name="JSS 1")
        for bad in ("20001", "-5", "12.5", "abc", "1e3", " 7 7"):
            r = self.client.post(self._enrol_url(ev), {f"enr_{row.pk}_em": bad, "autosave": "1", "manual": "1"})
            self.assertEqual(r.status_code, 400, bad)
        ok = self.client.post(self._enrol_url(ev), {f"enr_{row.pk}_em": "20000", f"enr_{row.pk}_ef": "0",
                                                    "autosave": "1", "manual": "1"})
        self.assertEqual(ok.status_code, 200)
        row.refresh_from_db()
        self.assertEqual((row.enrolled_male, row.enrolled_female), (20000, 0))

    def test_form_03_boys_and_girls_limits_and_hod_choice(self):
        ev = self._new_eval()
        url = reverse("evaluation_edit", args=[ev.pk])
        base = {"term_session": "T1", "num_boys": "20000", "num_girls": "20001", "num_hods": "6", "autosave": "1"}
        r = self.client.post(url, base)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Number of girls", " ".join(r.json()["problems"]))
        r = self.client.post(url, {**base, "num_girls": "-1"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post(url, {**base, "num_girls": "19999", "num_hods": "9"})
        self.assertEqual(r.status_code, 400)              # only 0 to 5 and "6 or more" are choices
        r = self.client.post(url, {**base, "num_girls": "19999"})
        self.assertEqual(r.status_code, 200)
        ev.refresh_from_db()
        self.assertEqual((ev.num_boys, ev.num_girls, ev.num_hods), (20000, 19999, 6))
        page = self.client.get(url).content.decode()
        self.assertIn("6 or more", page)
        self.assertIn('max="20000"', page)

    def test_negative_and_blank_numbers_are_ignored(self):
        self.assertEqual([services.to_count(v) for v in ("5", "0", "-3", "", "abc", None)], [5, 0, None, None, None, None])

    def test_forms_are_read_only_after_submission_and_hidden_from_heads(self):
        ev = self._new_eval()
        self._post_full(ev)
        row = ev.enrolment.first()
        self.assertEqual(self.client.post(reverse("evaluation_enrolment", args=[ev.pk]), {f"enr_{row.pk}_em": "9"}).status_code, 403)
        self.assertContains(self.client.get(reverse("evaluation_records", args=[ev.pk])), "can no longer be edited")
        self.client.logout()
        self.login("head1")
        self.assertEqual(self.client.get(reverse("evaluation_records", args=[self.ev.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("evaluation_enrolment", args=[self.ev.pk])).status_code, 403)

    def test_demo_evaluation_has_records_and_enrolment(self):
        self.assertGreater(self.ev.records_checked, 20)
        self.assertEqual(self.ev.classes_filled, 3)
        self.login("lead1")
        self.assertContains(self.client.get(reverse("evaluation_enrolment", args=[self.ev.pk])), "JSS 1")


class RecommendationWorkflow(Base):
    def test_tc6_create_recommendation(self):
        self.login("lead1")
        resp = self.client.post(reverse("recommendation_add", args=[self.ev.pk]), {
            "action_required": "Build a toilet block", "owner": "SBMC",
            "due_date": (date.today() + timedelta(days=60)).isoformat()})
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Recommendation.objects.filter(action_required="Build a toilet block").exists())

    def test_past_due_date_rejected(self):
        self.login("lead1")
        resp = self.client.post(reverse("recommendation_add", args=[self.ev.pk]), {
            "action_required": "X", "owner": "Y", "due_date": (date.today() - timedelta(days=1)).isoformat()})
        self.assertEqual(resp.status_code, 200)

    def test_tc7_head_updates_status_with_note_and_history_kept(self):
        rec = Recommendation.objects.get(status="open")
        self.login("head1")
        self.client.post(reverse("recommendation_detail", args=[rec.pk]), {"new_status": "resolved", "note": "Windows repaired"})
        rec.refresh_from_db()
        self.assertEqual(rec.status, "resolved")
        self.assertEqual(StatusUpdate.objects.filter(recommendation=rec).count(), 1)

    def test_resolved_requires_note_or_file(self):
        rec = Recommendation.objects.get(status="open")
        self.login("head1")
        self.client.post(reverse("recommendation_detail", args=[rec.pk]), {"new_status": "resolved", "note": ""})
        rec.refresh_from_db()
        self.assertEqual(rec.status, "open")

    def test_tc8_overdue_flag(self):
        rec = Recommendation.objects.get(status="open")
        self.assertTrue(rec.is_overdue)
        rec.due_date = date.today() + timedelta(days=3)
        self.assertFalse(rec.is_overdue)

    def test_tc9_evaluator_verifies_resolved_item(self):
        rec = Recommendation.objects.get(status="resolved")
        self.login("evaluator1")
        self.client.post(reverse("recommendation_detail", args=[rec.pk]), {"new_status": "verified", "note": "Checked on site"})
        rec.refresh_from_db()
        self.assertEqual(rec.status, "verified")

    def test_head_cannot_verify_own_work(self):
        rec = Recommendation.objects.get(status="resolved")
        self.login("head1")
        self.client.post(reverse("recommendation_detail", args=[rec.pk]), {"new_status": "verified", "note": "ok"})
        rec.refresh_from_db()
        self.assertEqual(rec.status, "resolved")

    def test_tc10_follow_through_for_fair_or_worse(self):
        self.assertTrue(self.ev.needs_follow_through())
        self.ev.overall_grade = 2
        self.assertFalse(self.ev.needs_follow_through())

    def test_tc11_audit_log_records_status_change(self):
        rec = Recommendation.objects.get(status="open")
        self.login("head1")
        self.client.post(reverse("recommendation_detail", args=[rec.pk]), {"new_status": "in_progress", "note": "Started"})
        self.login("Admin_Munira_AM")
        resp = self.client.get(reverse("audit_log"))
        self.assertContains(resp, "Changed recommendation status")

    def test_csv_export_and_summary(self):
        self.login("supervisor1")
        resp = self.client.get(reverse("recommendation_list") + "?export=csv")
        self.assertIn("text/csv", resp["Content-Type"])
        self.assertEqual(self.client.get(reverse("summary")).status_code, 200)

    def test_all_pages_render_for_each_role(self):
        for user in ["Admin_Munira_AM", "lead1", "evaluator1", "reader1", "supervisor1", "head1"]:
            self.client.logout()
            self.login(user)
            for name in ["dashboard", "evaluation_list", "recommendation_list"]:
                self.assertEqual(self.client.get(reverse(name)).status_code, 200, (user, name))
            self.assertEqual(self.client.get(reverse("recommendation_detail", args=[Recommendation.objects.first().pk])).status_code
                             in (200, 404), True)


class SubmissionRules(FormHelpers, Base):
    def test_submission_needs_form02_records_but_not_forms_01_and_04(self):
        ev = self._new_eval()
        services.ensure_rows(ev)
        text = " ".join(services.submission_errors(ev))
        self.assertIn("Form 02", text)
        self.assertNotIn("Form 01", text)
        self.assertNotIn("Form 04", text)
        ev.record_checks.update(available=True, up_to_date=True)
        self.assertNotIn("Form 0", " ".join(services.submission_errors(ev)))

    def test_lead_can_submit_without_lessons_or_enrolment(self):
        ev = self._new_eval()
        services.ensure_rows(ev)
        ev.record_checks.update(available=True, up_to_date=True)
        data = {"overall_grade": 3, "summary": "S", "submit": "1"}
        for i in Indicator.objects.all():
            data[f"ind_{i.pk}"] = 3
        for a in Aspect.objects.all():
            data.update({f"grade_{a.number}": 3, f"strengths_{a.number}": "x"})
        self.client.post(reverse("evaluation_edit", args=[ev.pk]), data)
        ev.refresh_from_db()
        self.assertEqual(ev.status, Evaluation.SUBMITTED)


class LeadOnlyForms(FormHelpers, Base):
    """Forms 03 and 02 belong to the lead of the visit; other team evaluators do not see them."""

    def _visit_with_team(self):
        ev = self._new_eval()
        ev.team.add(User.objects.get(username="evaluator1"))
        self.client.logout()
        return ev

    def test_team_evaluator_cannot_open_form03_form02_or_report(self):
        ev = self._visit_with_team()
        self.login("evaluator1")
        for name in ("evaluation_edit", "evaluation_records", "report_pdf"):
            self.assertEqual(self.client.get(reverse(name, args=[ev.pk])).status_code, 403, name)
        self.assertEqual(self.client.post(reverse("evaluation_records", args=[ev.pk]), {}).status_code, 403)

    def test_team_evaluator_still_works_on_forms_01_and_04(self):
        ev = self._visit_with_team()
        self.login("evaluator1")
        self.assertEqual(self.client.get(reverse("lesson_list", args=[ev.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("lesson_new", args=[ev.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("evaluation_enrolment", args=[ev.pk])).status_code, 200)

    def test_overview_hides_aspects_and_form_tabs_from_team_evaluator(self):
        ev = self._visit_with_team()
        self.login("evaluator1")
        page = self.client.get(reverse("evaluation_detail", args=[ev.pk]))
        self.assertContains(page, "filled in by the lead evaluator")
        self.assertNotContains(page, "Form 02 School records")
        self.assertNotContains(page, "Form 03 Evaluator")
        self.client.logout()
        self.login("lead1")
        page = self.client.get(reverse("evaluation_detail", args=[ev.pk]))
        self.assertContains(page, "Form 02 School records")
        self.assertNotContains(page, "filled in by the lead evaluator")

    def test_lead_edits_records_and_qa_staff_can_only_look(self):
        ev = self._visit_with_team()
        self.login("lead1")
        self.assertEqual(self.client.post(reverse("evaluation_records", args=[ev.pk]), {}).status_code, 302)
        self.client.logout()
        for user in ("Admin_Munira_AM", "supervisor1"):
            self.login(user)
            self.assertEqual(self.client.get(reverse("evaluation_records", args=[ev.pk])).status_code, 200)
            self.assertEqual(self.client.post(reverse("evaluation_records", args=[ev.pk]), {}).status_code, 403)
            self.client.logout()

    def test_lead_is_chosen_per_visit_not_by_account_role(self):
        ev = self._visit_with_team()
        ev.lead_evaluator = User.objects.get(username="evaluator1")     # an Evaluator account leads this visit
        ev.save()
        self.login("evaluator1")
        self.assertEqual(self.client.get(reverse("evaluation_edit", args=[ev.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("evaluation_records", args=[ev.pk])).status_code, 200)
        self.client.logout()
        self.login("lead1")                                              # no longer on this visit at all
        self.assertEqual(self.client.get(reverse("evaluation_edit", args=[ev.pk])).status_code, 404)


class FollowThroughForm05(Base):
    def _ft(self):
        return FollowThrough.objects.get(evaluation=self.ev)

    def _items_post(self, ft, **extra):
        data = {"present_date": date.today().isoformat(), "lead_comments": "Good progress."}
        for it in ft.items.all():
            data[f"item_{it.pk}_action"] = "Done"
            data[f"item_{it.pk}_status"] = "resolved"
        data.update(extra)
        return data

    def test_observations_come_from_previous_recommendations(self):
        ft = self._ft()
        services.ensure_follow_through_rows(ft)
        services.ensure_follow_through_rows(ft)               # repeat adds nothing
        self.assertEqual(ft.items.count(), self.ev.recommendations.count())
        self.assertEqual(ft.enrolment.count(), 6)

    def test_save_then_close_by_lead(self):
        ft = self._ft()
        self.login("lead1")
        self.client.get(reverse("followthrough_detail", args=[ft.pk]))
        self.client.post(reverse("followthrough_detail", args=[ft.pk]), self._items_post(ft, save="1"))
        ft.refresh_from_db()
        self.assertFalse(ft.completed)
        self.assertEqual(ft.status, "In progress")
        self.client.post(reverse("followthrough_detail", args=[ft.pk]), self._items_post(ft, close="1"))
        ft.refresh_from_db()
        self.assertTrue(ft.completed)
        self.assertEqual(ft.status, "Closed")
        # read-only after closing
        resp = self.client.post(reverse("followthrough_detail", args=[ft.pk]), self._items_post(ft, save="1"))
        self.assertEqual(resp.status_code, 403)

    def test_close_blocked_without_comments(self):
        ft = self._ft()
        self.login("lead1")
        self.client.get(reverse("followthrough_detail", args=[ft.pk]))
        resp = self.client.post(reverse("followthrough_detail", args=[ft.pk]),
                                self._items_post(ft, lead_comments="", close="1"))
        ft.refresh_from_db()
        self.assertFalse(ft.completed)
        self.assertContains(resp, "comments of the lead evaluator")

    def test_only_lead_can_close_evaluator_can_save(self):
        ft = self._ft()
        self.login("evaluator1")                              # on the team, not the lead role
        self.client.get(reverse("followthrough_detail", args=[ft.pk]))
        self.assertEqual(self.client.post(reverse("followthrough_detail", args=[ft.pk]),
                                          self._items_post(ft, close="1")).status_code, 403)
        self.assertEqual(self.client.post(reverse("followthrough_detail", args=[ft.pk]),
                                          self._items_post(ft, save="1")).status_code, 302)

    def test_reader_and_head_cannot_edit(self):
        ft = self._ft()
        self.login("reader1")
        self.assertEqual(self.client.post(reverse("followthrough_detail", args=[ft.pk]), {"save": "1"}).status_code, 403)
        self.client.logout()
        self.login("head1")
        self.assertEqual(self.client.post(reverse("followthrough_detail", args=[ft.pk]), {"save": "1"}).status_code, 403)


class ReportsPolymorphism(Base):
    def test_both_pdfs_generate(self):
        self.login("lead1")
        ft = FollowThrough.objects.get(evaluation=self.ev)
        for name, arg in (("report_pdf", self.ev.pk), ("followthrough_pdf", ft.pk)):
            resp = self.client.get(reverse(name, args=[arg]))
            self.assertEqual(resp.status_code, 200)
            self.assertTrue(resp.content.startswith(b"%PDF"))

    def test_pdf_survives_special_characters(self):
        self.ev.summary = "<b>Bad & <unclosed tag"
        self.ev.school_description = "A < B & C\nsecond line"
        self.ev.save()
        self.login("lead1")
        self.assertEqual(self.client.get(reverse("report_pdf", args=[self.ev.pk])).status_code, 200)

    def test_empty_section_is_left_out(self):
        from .reports import LessonsSection, make_styles
        ev = Evaluation.objects.create(school=self.other, lead_evaluator=User.objects.get(username="lead1"))
        self.assertEqual(LessonsSection(make_styles(), ev).build(), [])


class EveryPageLoads(Base):
    """Crawl test: no screen may crash for any role."""

    def test_every_page_loads_for_every_role(self):
        ft = FollowThrough.objects.get(evaluation=self.ev)
        lesson = self.ev.lesson_observations.first()
        rec = self.ev.recommendations.first()
        pages = [reverse(n) for n in ("dashboard", "school_list", "evaluation_list", "recommendation_list",
                                      "followthrough_list", "summary", "audit_log")]
        pages += [reverse("evaluation_detail", args=[self.ev.pk]), reverse("evaluation_edit", args=[self.ev.pk]),
                  reverse("evaluation_records", args=[self.ev.pk]), reverse("evaluation_enrolment", args=[self.ev.pk]),
                  reverse("lesson_list", args=[self.ev.pk]), reverse("lesson_new", args=[self.ev.pk]),
                  reverse("lesson_detail", args=[lesson.pk]), reverse("recommendation_detail", args=[rec.pk]),
                  reverse("followthrough_detail", args=[ft.pk]), reverse("report_pdf", args=[self.ev.pk]),
                  reverse("followthrough_pdf", args=[ft.pk])]
        for user in ("Admin_Munira_AM", "lead1", "evaluator1", "reader1", "supervisor1", "head1", "head2"):
            self.client.logout()
            self.login(user)
            for url in pages:
                code = self.client.get(url).status_code
                self.assertIn(code, (200, 302, 403, 404), f"{user} {url} -> {code}")


class AnalyticsFigures(Base):
    def test_grade_distribution_counts_approved_only(self):
        from . import analytics
        dist = {d["grade"]: d["count"] for d in analytics.grade_distribution()}
        self.assertEqual(dist[3], 1)                          # the demo evaluation is approved, grade 3
        Evaluation.objects.create(school=self.other, lead_evaluator=User.objects.get(username="lead1"), overall_grade=1)
        dist = {d["grade"]: d["count"] for d in analytics.grade_distribution()}
        self.assertEqual(dist[1], 0)                          # a draft is not counted

    def test_summary_page_loads(self):
        self.login("supervisor1")
        self.assertContains(self.client.get(reverse("summary")), "Average grade by Aspect")


class SignInChoices(Base):
    """Comeback users: Remember me, and no second sign-in when a session is still alive."""

    def test_remember_me_keeps_the_session_for_fourteen_days(self):
        self.client.post(reverse("login"), {"username": "lead1", "password": "Demo@12345", "remember": "on"})
        self.assertEqual(self.client.session.get_expiry_age(), 14 * 86400)

    def test_without_remember_me_the_session_ends_when_the_browser_closes(self):
        self.client.post(reverse("login"), {"username": "lead1", "password": "Demo@12345"})
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_signed_in_user_opening_the_sign_in_page_goes_to_the_dashboard(self):
        self.login("lead1")
        self.assertRedirects(self.client.get(reverse("login")), reverse("dashboard"))

    def test_sign_in_page_offers_password_manager_and_remember_choice(self):
        page = self.client.get(reverse("login"))
        self.assertContains(page, 'autocomplete="username"')
        self.assertContains(page, 'autocomplete="current-password"')
        self.assertContains(page, "Keep me signed in")


class BackgroundSaving(FormHelpers, Base):
    """The answers the browser script depends on: JSON, never a redirect, and work is never thrown away."""

    def _draft(self):
        ev = self._new_eval()
        services.ensure_rows(ev)
        return ev

    def test_autosave_of_form03_saves_and_answers_json(self):
        ev = self._draft()
        first = Indicator.objects.first()
        resp = self.client.post(reverse("evaluation_edit", args=[ev.pk]), {"autosave": "1", f"ind_{first.pk}": "2", "overall_grade": "3"})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["ok"])
        self.assertEqual(IndicatorRating.objects.get(evaluation=ev, indicator=first).rating, 2)

    def test_autosave_does_not_fill_the_audit_log_but_a_save_press_does(self):
        from .models import AuditLog
        ev = self._draft()
        url = reverse("evaluation_edit", args=[ev.pk])
        before = AuditLog.objects.filter(action="Saved evaluation draft").count()
        self.client.post(url, {"autosave": "1"})
        self.assertEqual(AuditLog.objects.filter(action="Saved evaluation draft").count(), before)
        self.client.post(url, {"autosave": "1", "manual": "1"})
        self.assertEqual(AuditLog.objects.filter(action="Saved evaluation draft").count(), before + 1)

    def test_autosave_never_submits(self):
        ev = self._draft()
        self.client.post(reverse("evaluation_edit", args=[ev.pk]), {"autosave": "1", "submit": "1"})
        ev.refresh_from_db()
        self.assertEqual(ev.status, Evaluation.DRAFT)

    def test_invalid_value_gives_a_plain_json_message_and_status_400(self):
        ev = self._draft()
        resp = self.client.post(reverse("evaluation_edit", args=[ev.pk]), {"autosave": "1", "overall_grade": "99"})
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.json()["ok"])
        self.assertTrue(resp.json()["problems"])

    def test_a_new_lesson_is_not_created_by_autosave(self):
        ev = self._draft()
        resp = self.client.post(reverse("lesson_new", args=[ev.pk]), {"autosave": "1", "teacher_name": "X"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(ev.lesson_observations.count(), 0)

    def test_records_and_enrolment_autosave(self):
        ev = self._draft()
        self.assertTrue(self.client.post(reverse("evaluation_records", args=[ev.pk]), {"autosave": "1"}).json()["ok"])
        self.assertTrue(self.client.post(reverse("evaluation_enrolment", args=[ev.pk]), {"autosave": "1"}).json()["ok"])

    def test_autosave_is_refused_for_someone_without_access(self):
        ev = self._draft()
        ev.team.add(User.objects.get(username="evaluator1"))
        self.client.logout()
        self.login("evaluator1")
        self.assertEqual(self.client.post(reverse("evaluation_edit", args=[ev.pk]), {"autosave": "1"}).status_code, 403)

    def test_ajax_status_change_and_ajax_refusal(self):
        rec = Recommendation.objects.filter(status="open").first()
        self.login("head1")
        url = reverse("recommendation_detail", args=[rec.pk])
        refused = self.client.post(url, {"ajax": "1", "new_status": "resolved", "note": ""})
        self.assertEqual(refused.status_code, 400)
        self.assertTrue(refused.json()["problems"])
        ok = self.client.post(url, {"ajax": "1", "new_status": "in_progress", "note": "Started"})
        self.assertTrue(ok.json()["ok"])

    def test_ajax_lesson_delete(self):
        ev = self._draft()
        self._fill_supporting_forms(ev)
        lesson = ev.lesson_observations.first()
        resp = self.client.post(reverse("lesson_delete", args=[lesson.pk]), {"ajax": "1"})
        self.assertTrue(resp.json()["ok"])
        self.assertFalse(LessonObservation.objects.filter(pk=lesson.pk).exists())


class ComebackConveniences(FormHelpers, Base):
    def test_dashboard_lists_unfinished_work_with_continue_links(self):
        ev = self._new_eval()
        self.client.get(reverse("dashboard"))
        page = self.client.get(reverse("dashboard"))
        self.assertContains(page, "Continue where you stopped")
        self.assertContains(page, ev.school.name)
        self.assertContains(page, reverse("evaluation_detail", args=[ev.pk]))

    def test_finished_work_is_not_listed(self):
        self.login("lead1")                              # the demo evaluation is already approved
        self.assertNotContains(self.client.get(reverse("dashboard")), "Continue where you stopped")

    def test_a_new_lesson_starts_with_the_evaluator_details_already_given(self):
        ev = self._new_eval()
        LessonObservation.objects.create(evaluation=ev, observation_no=1, teacher_name="A", class_name="JSS 1", subject="Maths",
                                         evaluator_id="EQAA/77", evaluator_gsm="08030000000")
        form = self.client.get(reverse("lesson_new", args=[ev.pk])).context["form"]
        self.assertEqual(form.initial["evaluator_id"], "EQAA/77")
        self.assertEqual(form.initial["evaluator_gsm"], "08030000000")


class FriendlyFailures(Base):
    """A person should meet plain words and a Try again button, never a bare technical message."""

    def test_page_not_found_is_explained(self):
        self.login("lead1")
        resp = self.client.get("/no/such/page/")
        self.assertContains(resp, "We could not find that page", status_code=404)
        self.assertContains(resp, "Go back", status_code=404)

    def test_access_refused_is_explained_and_nothing_is_said_to_be_lost(self):
        self.login("head1")
        resp = self.client.get(reverse("school_new"))
        self.assertContains(resp, "do not have access", status_code=403)

    def test_expired_safety_token_gives_a_friendly_page_with_try_again(self):
        from django.test import Client
        strict = Client(enforce_csrf_checks=True)
        resp = strict.post(reverse("login"), {"username": "lead1", "password": "Demo@12345"})
        self.assertContains(resp, "open for too long", status_code=403)
        self.assertContains(resp, "Try again", status_code=403)
        self.assertContains(resp, "Nothing was deleted", status_code=403)

    def test_expired_token_in_a_background_save_gets_json_so_the_script_can_say_so(self):
        from django.test import Client
        strict = Client(enforce_csrf_checks=True)
        resp = strict.post(reverse("login"), {}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp["X-QA-Reason"], "session")
        self.assertFalse(resp.json()["ok"])

    def test_server_error_page_is_plain_words_with_try_again(self):
        from django.test import RequestFactory
        from django.views.defaults import server_error
        resp = server_error(RequestFactory().get("/"))
        body = resp.content.decode()
        self.assertEqual(resp.status_code, 500)
        self.assertIn("Something went wrong on our side", body)
        self.assertIn("Try again", body)
        self.assertIn("already saved is safe", body)

    def test_session_ending_during_a_background_save_redirects_to_sign_in(self):
        ev = Evaluation.objects.get(school=self.school)
        resp = self.client.post(reverse("evaluation_edit", args=[ev.pk]), {"autosave": "1"}, follow=True)
        self.assertTrue(resp.redirect_chain)
        self.assertIn("/login/", resp.redirect_chain[-1][0])


class AccountsAndLockout(Base):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        super().setUp()

    def test_one_sign_in_page_no_role_dropdown(self):
        page = self.client.get(reverse("login")).content.decode()
        self.assertIn("QA Evaluation Tracker", page)
        self.assertIn("Zamfara State Education Quality Assurance", page)
        self.assertNotIn("Sign in as", page)

    def test_five_wrong_passwords_pause_the_account(self):
        for _ in range(5):
            self.client.post(reverse("login"), {"username": "evaluator1", "password": "nope"})
        r = self.client.post(reverse("login"), {"username": "evaluator1", "password": "Demo@12345"})
        self.assertContains(r, "paused")

    def test_good_sign_in_clears_the_count(self):
        for _ in range(3):
            self.client.post(reverse("login"), {"username": "evaluator1", "password": "nope"})
        r = self.client.post(reverse("login"), {"username": "evaluator1", "password": "Demo@12345"})
        self.assertEqual(r.status_code, 302)

    def test_only_admin_sees_user_screens(self):
        for name in ("lead1", "evaluator1", "head1", "supervisor1", "reader1"):
            self.login(name)
            self.assertEqual(self.client.get(reverse("user_list")).status_code, 403, name)
            self.client.logout()

    def test_admin_adds_user_who_can_sign_in(self):
        self.login("Admin_Munira_AM")
        r = self.client.post(reverse("user_new"), {"username": "newbie", "first_name": "N", "last_name": "B",
                            "role": "evaluator", "password1": "Zamfara#2026x", "password2": "Zamfara#2026x"})
        self.assertEqual(r.status_code, 302)
        self.client.logout()
        self.assertTrue(self.client.login(username="newbie", password="Zamfara#2026x"))
        self.assertEqual(User.objects.get(username="newbie").profile.role, "evaluator")

    def test_weak_password_refused_and_head_needs_school(self):
        self.login("Admin_Munira_AM")
        r = self.client.post(reverse("user_new"), {"username": "weak", "role": "evaluator",
                             "password1": "12345678", "password2": "12345678"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(username="weak").exists())
        r = self.client.post(reverse("user_new"), {"username": "hh", "role": "head",
                             "password1": "Zamfara#2026x", "password2": "Zamfara#2026x"})
        self.assertContains(r, "Choose the school")

    def test_admin_resets_password_and_switches_off_user(self):
        self.login("Admin_Munira_AM")
        u = User.objects.get(username="evaluator1")
        self.client.post(reverse("user_password", args=[u.pk]), {"password1": "Zamfara#2026x", "password2": "Zamfara#2026x"})
        self.assertTrue(User.objects.get(pk=u.pk).check_password("Zamfara#2026x"))
        self.client.post(reverse("user_edit", args=[u.pk]), {"role": "evaluator"})  # is_active ticked off
        self.assertFalse(User.objects.get(pk=u.pk).is_active)

    def test_admin_cannot_demote_or_switch_off_self(self):
        self.login("Admin_Munira_AM")
        me = User.objects.get(username="Admin_Munira_AM")
        self.client.post(reverse("user_edit", args=[me.pk]), {"first_name": "A", "role": "evaluator"})
        me.refresh_from_db()
        self.assertTrue(me.is_active)
        self.assertEqual(me.profile.role, "admin")

    def test_user_changes_own_password(self):
        self.login("evaluator1")
        r = self.client.post(reverse("password_change"), {"old_password": "Demo@12345",
                             "new_password1": "Zamfara#2026x", "new_password2": "Zamfara#2026x"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(User.objects.get(username="evaluator1").check_password("Zamfara#2026x"))


class ForcedPasswordChange(Base):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        super().setUp()

    def _make_temp_user(self):
        self.login("Admin_Munira_AM")
        self.client.post(reverse("user_new"), {"username": "temp1", "role": "evaluator",
                         "password1": "Zamfara#Temp1", "password2": "Zamfara#Temp1"})
        self.client.logout()

    def test_user_with_temporary_password_must_choose_their_own(self):
        self._make_temp_user()
        self.assertTrue(self.client.login(username="temp1", password="Zamfara#Temp1"))
        for name in ("dashboard", "evaluation_list", "school_list"):
            r = self.client.get(reverse(name))
            self.assertRedirects(r, reverse("password_change"), fetch_redirect_response=False)
        page = self.client.get(reverse("password_change"))
        self.assertContains(page, "temporary password")
        self.assertEqual(self.client.post(reverse("logout")).status_code, 302)   # signing out is always allowed

    def test_new_password_must_differ_and_then_everything_opens(self):
        self._make_temp_user()
        self.client.login(username="temp1", password="Zamfara#Temp1")
        same = self.client.post(reverse("password_change"), {"old_password": "Zamfara#Temp1",
                                "new_password1": "Zamfara#Temp1", "new_password2": "Zamfara#Temp1"})
        self.assertContains(same, "different from the temporary one")
        done = self.client.post(reverse("password_change"), {"old_password": "Zamfara#Temp1",
                                "new_password1": "Mine#Own2026", "new_password2": "Mine#Own2026"})
        self.assertEqual(done.status_code, 302)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_admin_reset_makes_the_next_sign_in_force_a_change(self):
        self.login("Admin_Munira_AM")
        u = User.objects.get(username="evaluator1")
        self.client.post(reverse("user_password", args=[u.pk]), {"password1": "Zamfara#Reset1", "password2": "Zamfara#Reset1"})
        self.client.logout()
        self.client.login(username="evaluator1", password="Zamfara#Reset1")
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("password_change"), fetch_redirect_response=False)

    def test_demo_accounts_are_not_forced(self):
        self.login("evaluator1")
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)


class EmptyScreens(Base):
    def test_empty_lists_say_what_to_do_next(self):
        from tracker.models import Evaluation as E, School as S
        E.objects.all().delete()
        self.login("lead1")
        self.assertContains(self.client.get(reverse("evaluation_list")), "Press the green")
        self.assertContains(self.client.get(reverse("recommendation_list")), "appear here after an evaluation is approved")
        self.assertContains(self.client.get(reverse("followthrough_list")), "planned automatically")
        self.client.logout()
        self.login("Admin_Munira_AM")
        S.objects.all().delete()
        self.assertContains(self.client.get(reverse("school_list")), "Add school")

    def test_demo_accounts_include_three_evaluators_and_munira(self):
        for name in ("evaluator1", "evaluator2", "evaluator3", "Admin_Munira_AM"):
            self.assertTrue(User.objects.filter(username=name).exists(), name)
        self.assertEqual(User.objects.get(username="Admin_Munira_AM").first_name, "Munira")


class SecondaryOnly(Base):
    def test_no_nursery_or_primary_rows_anywhere(self):
        ev = Evaluation.objects.get(pk=self.ev.pk)
        levels = set(ev.enrolment.values_list("level", flat=True)) | set(ev.staff.values_list("level", flat=True))
        self.assertEqual(levels, {"secondary"})
        self.assertEqual(sorted(ev.enrolment.values_list("class_name", flat=True)),
                         ["JSS 1", "JSS 2", "JSS 3", "SS 1", "SS 2", "SS 3"])


class HostedDemoSetup(Base):
    """`create_testers` prepares a public demo safely: own temporary passwords, practice visits, demo logins closed."""
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        super().setUp()
        import os, tempfile
        from django.core.management import call_command
        self.out = os.path.join(tempfile.mkdtemp(), "testers.csv")
        call_command("create_testers", out=self.out, verbosity=0)

    def _accounts(self):
        import csv
        with open(self.out, encoding="utf-8") as f:
            return {r["username"]: r for r in csv.DictReader(f)}

    def test_ten_testers_each_with_own_password_that_must_be_changed(self):
        accounts = self._accounts()
        testers = [a for a in accounts if a.startswith("tester")]
        self.assertEqual(len(testers), 10)
        self.assertEqual(len({accounts[a]["temporary password"] for a in accounts}), 11)    # all different
        c = self.client_class()
        self.assertTrue(c.login(username="tester03", password=accounts["tester03"]["temporary password"]))
        self.assertRedirects(c.get(reverse("dashboard")), reverse("password_change"), fetch_redirect_response=False)

    def test_shared_demo_accounts_cannot_sign_in_any_more(self):
        for name in ("lead1", "evaluator1", "head1", "supervisor1"):
            self.assertFalse(self.client_class().login(username=name, password="Demo@12345"), name)
        self.assertFalse(self.client_class().login(username="Admin_Munira_AM", password="Demo@12345"))

    def test_testers_have_something_to_work_on(self):
        accounts = self._accounts()
        from tracker.models import Evaluation as E
        practice = E.objects.filter(summary__startswith="PRACTICE")
        self.assertEqual(practice.count(), 4)
        self.assertEqual(practice.filter(lead_evaluator__username="tester01", status="draft").count(), 1)
        self.assertEqual(practice.filter(lead_evaluator__username="tester02", status="draft").count(), 1)
        self.assertEqual(practice.filter(status="submitted").count(), 2)
        c = self.client_class()
        c.login(username="tester03", password=accounts["tester03"]["temporary password"])
        c.post(reverse("password_change"), {"old_password": accounts["tester03"]["temporary password"],
                                             "new_password1": "Mine#Own2026", "new_password2": "Mine#Own2026"})
        self.assertContains(c.get(reverse("evaluation_list")), "Demo Day Secondary School")

    def test_running_it_twice_keeps_passwords_and_visits(self):
        from django.core.management import call_command
        from tracker.models import Evaluation as E
        before = self._accounts()["tester03"]["temporary password"]
        import os, tempfile
        out2 = os.path.join(tempfile.mkdtemp(), "again.csv")
        call_command("create_testers", out=out2, verbosity=0)
        self.assertEqual(E.objects.filter(summary__startswith="PRACTICE").count(), 4)
        self.assertTrue(self.client_class().login(username="tester03", password=before))
