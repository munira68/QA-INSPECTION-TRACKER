import csv
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from . import forms as f
from . import services
from .models import (AuditLog, Evaluation, FollowThrough, GRADE_CHOICES, LessonObservation, Profile, Recommendation,
                     School, StatusUpdate, log)
from . import analytics
from .autosave import invalid as autosave_invalid, is_autosave, is_background, saved as autosave_saved
from .reports import build_follow_through_report, build_report
from .permissions import (can_close_follow_through, can_edit_evaluation, can_edit_lead_forms, can_view_lead_forms, can_edit_follow_through, can_manage_recommendations, can_update_recommendation,
                          role_of, roles_required, visible_evaluations)

ALL_STAFF = (Profile.ADMIN, Profile.LEAD, Profile.EVALUATOR, Profile.READER, Profile.SUPERVISOR)


def visible_recommendations(user):
    return Recommendation.objects.select_related("evaluation__school", "aspect").filter(
        evaluation__in=visible_evaluations(user)).distinct()


# ------------------------------------------------------------------ sign-in
from .accounts import AdminResetPasswordForm, NewPasswordChangeForm, SignInForm, UserCreateForm, UserEditForm
from django.contrib.auth.views import PasswordChangeView
from django.contrib.auth import get_user_model


class SignInView(LoginView):
    """Sign-in with a Remember me choice. Someone who is already signed in is sent straight to the dashboard
    (they come back where they left off, and nothing is typed again)."""
    template_name = "tracker/login.html"
    authentication_form = SignInForm
    redirect_authenticated_user = True
    KEEP_DAYS = 14

    def form_valid(self, form):
        response = super().form_valid(form)
        # ticked: stay signed in on this device for two weeks; not ticked: signed out when the browser closes
        self.request.session.set_expiry(self.KEEP_DAYS * 86400 if self.request.POST.get("remember") else 0)
        return response


# ------------------------------------------------------------------ dashboard
@login_required
def dashboard(request):
    recs = visible_recommendations(request.user)
    today = timezone.localdate()
    overdue = [r for r in recs.filter(status__in=["open", "in_progress"], due_date__lt=today)]
    ctx = {
        "role": role_of(request.user),
        "n_evals": visible_evaluations(request.user).count(),
        "n_open": recs.filter(status="open").count(),
        "n_progress": recs.filter(status="in_progress").count(),
        "n_resolved": recs.filter(status="resolved").count(),
        "n_verified": recs.filter(status="verified").count(),
        "overdue": overdue[:8], "n_overdue": len(overdue),
        "awaiting_review": Evaluation.objects.filter(status=Evaluation.SUBMITTED).count()
        if role_of(request.user) == Profile.READER else None,
        "awaiting_check": recs.filter(status="resolved").count(),
        "unfinished": services.unfinished_work(request.user),
        "n_ft_due": FollowThrough.objects.filter(evaluation__in=visible_evaluations(request.user), completed=False,
                                                 planned_date__lte=today).count()
        if role_of(request.user) in ALL_STAFF else None,
    }
    return render(request, "tracker/dashboard.html", ctx)


# ------------------------------------------------------------------ schools
@roles_required(Profile.ADMIN, Profile.LEAD, Profile.EVALUATOR, Profile.READER, Profile.SUPERVISOR)
def school_list(request):
    return render(request, "tracker/school_list.html", {"schools": School.objects.all(), "role": role_of(request.user)})


@roles_required(Profile.ADMIN)
def school_form(request, pk=None):
    school = get_object_or_404(School, pk=pk) if pk else None
    form = f.SchoolForm(request.POST or None, instance=school)
    if request.method == "POST" and form.is_valid():
        s = form.save()
        log(request.user, "Saved school", s.name)
        messages.success(request, "School saved.")
        return redirect("school_list")
    return render(request, "tracker/form.html", {"form": form, "title": "Edit school" if school else "Add school"})


# ------------------------------------------------------------------ evaluations
@login_required
def evaluation_list(request):
    qs = visible_evaluations(request.user).distinct()
    school = request.GET.get("school")
    if school:
        qs = qs.filter(school_id=school)
    return render(request, "tracker/evaluation_list.html", {
        "evaluations": qs, "schools": School.objects.all(), "role": role_of(request.user)})


@roles_required(Profile.LEAD)
def evaluation_create(request):
    form = f.EvaluationCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        ev = form.save(commit=False)
        ev.lead_evaluator = request.user
        ev.save()
        form.save_m2m()
        services.start_evaluation(ev)          # business rule lives in the service layer
        return redirect("evaluation_edit", pk=ev.pk)
    return render(request, "tracker/form.html", {"form": form, "title": "Start a new evaluation",
        "note": "You become the lead evaluator of this visit. Only the lead fills Forms 03 and 02; the other evaluators on the team do Forms 01 and 04."})


@login_required
def evaluation_detail(request, pk):
    ev = get_object_or_404(visible_evaluations(request.user).distinct(), pk=pk)
    role = role_of(request.user)
    services.ensure_rows(ev)
    return render(request, "tracker/evaluation_detail.html", {
        "ev": ev, "blocks": services.aspect_blocks(ev), "recs": ev.recommendations.select_related("aspect"),
        "externals": ev.external_evaluators.all(),
        "can_edit": can_edit_evaluation(request.user, ev),
        "can_edit_lead": can_edit_lead_forms(request.user, ev),
        "show_form03": can_view_lead_forms(request.user, ev),
        "show_lessons": role != Profile.HEAD,
        "can_add_rec": can_manage_recommendations(request.user, ev),
        "can_review": role == Profile.READER and ev.status == Evaluation.SUBMITTED,
        "follow": ev.follow_throughs.all(),
    })


@login_required
def evaluation_edit(request, pk):
    ev = get_object_or_404(visible_evaluations(request.user).distinct(), pk=pk)
    if not can_edit_lead_forms(request.user, ev):          # Form 03 belongs to the lead of the visit
        raise PermissionDenied
    services.ensure_rows(ev)
    form = f.EvaluationDetailsForm(request.POST or None, instance=ev)
    errors = []
    if request.method == "POST" and form.is_valid():
        form.save()
        services.save_form03(ev, request.POST)       # always keep the work, even if it is not complete
        if is_autosave(request):
            return autosave_saved(request, "Saved evaluation draft", str(ev))
        if "submit" in request.POST:
            errors = services.submission_errors(ev)
            if not errors:
                services.submit_evaluation(ev, request.user)
                messages.success(request, "Evaluation submitted to the QA Readers.")
                return redirect("evaluation_detail", pk=ev.pk)
        else:
            log(request.user, "Saved evaluation draft", str(ev))
            messages.success(request, "Draft saved.")
            return redirect("evaluation_edit", pk=ev.pk)
    if is_autosave(request):                          # the form was not valid, so nothing was saved
        return autosave_invalid(form)
    externals = list(ev.external_evaluators.all())
    externals += [None] * max(0, 5 - len(externals))
    return render(request, "tracker/evaluation_edit.html", {
        "ev": ev, "form": form, "blocks": services.aspect_blocks(ev), "grade_choices": GRADE_CHOICES,
        "errors": errors, "externals": externals, "school": ev.school})


@roles_required(Profile.READER)
def evaluation_review(request, pk):
    ev = get_object_or_404(Evaluation, pk=pk, status=Evaluation.SUBMITTED)
    if request.method == "POST":
        try:
            services.review_evaluation(ev, request.user, request.POST.get("decision"), request.POST.get("comment", ""))
            messages.success(request, "Decision recorded.")
        except ValueError as e:
            if str(e) == "Unknown decision.":
                raise PermissionDenied
            messages.error(request, str(e))
    return redirect("evaluation_detail", pk=ev.pk)


# ---------------------------------------------------------------- Form 01: lesson observations
def _staff_evaluation(request, eval_pk):
    """An evaluation the user may see. School heads are not shown teacher-level lesson records."""
    ev = get_object_or_404(visible_evaluations(request.user).distinct(), pk=eval_pk)
    if role_of(request.user) == Profile.HEAD:
        raise PermissionDenied
    return ev


@login_required
def lesson_list(request, eval_pk):
    ev = _staff_evaluation(request, eval_pk)
    lessons = list(ev.lesson_observations.prefetch_related("ratings"))
    return render(request, "tracker/lesson_list.html", {
        "ev": ev, "lessons": lessons, "hint": services.lesson_hint(ev), "can_edit": can_edit_evaluation(request.user, ev)})


@login_required
def lesson_form(request, eval_pk, pk=None):
    ev = _staff_evaluation(request, eval_pk)
    if not can_edit_evaluation(request.user, ev):
        raise PermissionDenied
    obs = get_object_or_404(LessonObservation, pk=pk, evaluation=ev) if pk else None
    initial = {}
    if not obs:                                        # a new lesson starts with what the evaluator already gave
        initial = {"observed_on": ev.visit_date}
        last = ev.lesson_observations.order_by("-pk").first()
        if last:
            initial.update(evaluator_id=last.evaluator_id, evaluator_gsm=last.evaluator_gsm, observed_on=last.observed_on or ev.visit_date)
    form = f.LessonObservationForm(request.POST or None, instance=obs, initial=initial)
    if is_autosave(request) and not obs:             # a new lesson is created only by the Save button
        return autosave_invalid(message="This lesson has not been created yet. Press Save to create it.")
    if request.method == "POST" and form.is_valid():
        obs = form.save(commit=False)
        obs.evaluation = ev
        if not obs.observation_no or not pk:
            obs.observation_no = services.next_observation_no(ev)
        obs.save()
        services.save_lesson(obs, request.POST)
        if is_autosave(request):
            return autosave_saved(request, "Saved lesson observation", f"{ev}: {obs}")
        log(request.user, "Saved lesson observation", f"{ev}: {obs}")
        messages.success(request, "Lesson observation saved.")
        return redirect("lesson_list", eval_pk=ev.pk)
    if is_autosave(request):
        return autosave_invalid(form)
    return render(request, "tracker/lesson_form.html", {
        "ev": ev, "form": form, "obs": obs, "groups": services.lesson_groups(obs)})


@login_required
def lesson_detail(request, pk):
    obs = get_object_or_404(LessonObservation.objects.select_related("evaluation__school"), pk=pk)
    ev = _staff_evaluation(request, obs.evaluation_id)
    return render(request, "tracker/lesson_detail.html", {
        "ev": ev, "obs": obs, "groups": services.lesson_groups(obs), "can_edit": can_edit_evaluation(request.user, ev)})


@login_required
def lesson_delete(request, pk):
    obs = get_object_or_404(LessonObservation, pk=pk)
    ev = _staff_evaluation(request, obs.evaluation_id)
    if not can_edit_evaluation(request.user, ev) or request.method != "POST":
        raise PermissionDenied
    log(request.user, "Deleted lesson observation", f"{ev}: {obs}")
    obs.delete()
    if request.POST.get("ajax") == "1":
        return JsonResponse({"ok": True})
    messages.success(request, "Lesson observation deleted.")
    return redirect("lesson_list", eval_pk=ev.pk)


# ---------------------------------------------------------------- Form 02 and Form 04
@login_required
def records_form(request, pk):
    ev = _staff_evaluation(request, pk)
    if not can_view_lead_forms(request.user, ev):          # Form 02 belongs to the lead of the visit
        raise PermissionDenied
    services.ensure_rows(ev)
    editable = can_edit_lead_forms(request.user, ev)
    if request.method == "POST":
        if not editable:
            raise PermissionDenied
        services.save_records(ev, request.POST)
        if is_autosave(request):
            return autosave_saved(request, "Saved school records (Form 02)", str(ev))
        log(request.user, "Saved school records (Form 02)", str(ev))
        messages.success(request, "School records saved.")
        return redirect("evaluation_records", pk=ev.pk)
    return render(request, "tracker/records_form.html", {
        "ev": ev, "sections": services.record_sections(ev), "editable": editable, "can_edit": editable})


@login_required
def enrolment_form(request, pk):
    ev = _staff_evaluation(request, pk)
    services.ensure_rows(ev)
    editable = can_edit_evaluation(request.user, ev)
    if request.method == "POST":
        if not editable:
            raise PermissionDenied
        try:
            warnings = services.save_enrolment(ev, request.POST, strict=not is_background(request))
        except services.InvalidFigures as bad:
            if is_autosave(request):
                return autosave_invalid(message="Some figures need correcting, so nothing was saved yet.", problems=bad.problems)
            for p in bad.problems:
                messages.error(request, p)
            return redirect("evaluation_enrolment", pk=ev.pk)
        if is_autosave(request):
            return autosave_saved(request, "Saved enrolment and staff (Form 04)", str(ev), warnings)
        for warning in warnings:
            messages.warning(request, warning)
        log(request.user, "Saved enrolment and staff (Form 04)", str(ev))
        messages.success(request, "Enrolment and staff figures saved.")
        return redirect("evaluation_enrolment", pk=ev.pk)
    return render(request, "tracker/enrolment_form.html", {
        "ev": ev, "learner_groups": services.headcount_groups(ev.enrolment.all()),
        "staff_groups": services.headcount_groups(ev.staff.all()), "editable": editable, "can_edit": editable})


@login_required
def report_pdf(request, pk):
    ev = get_object_or_404(visible_evaluations(request.user).distinct(), pk=pk)
    if not can_view_lead_forms(request.user, ev):          # the report contains Forms 03 and 02
        raise PermissionDenied
    resp = HttpResponse(build_report(ev), content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="report_{ev.school.pk}_{ev.visit_date}.pdf"'
    log(request.user, "Generated report PDF", str(ev))
    return resp


# ------------------------------------------------------------------ recommendations
@login_required
def recommendation_list(request):
    qs = visible_recommendations(request.user)
    status = request.GET.get("status", "")
    school = request.GET.get("school", "")
    lga = request.GET.get("lga", "")
    today = timezone.localdate()
    if status == "overdue":
        qs = qs.filter(status__in=["open", "in_progress"], due_date__lt=today)
    elif status:
        qs = qs.filter(status=status)
    if school:
        qs = qs.filter(evaluation__school_id=school)
    if lga:
        qs = qs.filter(evaluation__school__lga=lga)
    if request.GET.get("export") == "csv":
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="recommendations.csv"'
        w = csv.writer(resp)
        w.writerow(["School", "LGA", "Action required", "Owner", "Due date", "Status"])
        for r in qs:
            w.writerow([r.evaluation.school.name, r.evaluation.school.lga, r.action_required, r.owner,
                        r.due_date, r.display_status])
        return resp
    return render(request, "tracker/recommendation_list.html", {
        "recs": qs, "schools": School.objects.all(), "status": status, "school": school, "lga": lga,
        "lgas": School.objects.order_by("lga").values_list("lga", flat=True).distinct(),
        "statuses": Recommendation.STATUS_CHOICES})


@login_required
def recommendation_add(request, eval_pk):
    ev = get_object_or_404(visible_evaluations(request.user).distinct(), pk=eval_pk)
    if not can_manage_recommendations(request.user, ev):
        raise PermissionDenied
    form = f.RecommendationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        r = form.save(commit=False)
        r.evaluation = ev
        r.save()
        log(request.user, "Added recommendation", f"{ev.school}: {r.action_required[:80]}")
        messages.success(request, "Recommendation recorded.")
        return redirect("evaluation_detail", pk=ev.pk)
    return render(request, "tracker/form.html", {"form": form, "title": f"New recommendation for {ev.school}"})


def _allowed_transitions(user, rec):
    role = role_of(user)
    if role == Profile.HEAD:
        return {"open": ["in_progress", "resolved"], "in_progress": ["resolved"]}.get(rec.status, [])
    return {"resolved": ["verified", "in_progress"]}.get(rec.status, [])


@login_required
def recommendation_detail(request, pk):
    rec = get_object_or_404(visible_recommendations(request.user), pk=pk)
    options = _allowed_transitions(request.user, rec) if can_update_recommendation(request.user, rec) else []
    choices = [(s, dict(Recommendation.STATUS_CHOICES)[s]) for s in options]
    form = f.StatusUpdateForm(request.POST or None, request.FILES or None, choices=choices) if choices else None
    if form is not None and request.method == "POST" and form.is_valid():
        new = form.cleaned_data["new_status"]
        if new not in options:
            raise PermissionDenied
        StatusUpdate.objects.create(recommendation=rec, old_status=rec.status, new_status=new,
                                    note=form.cleaned_data["note"], evidence_file=form.cleaned_data["evidence_file"] or "",
                                    updated_by=request.user)
        log(request.user, "Changed recommendation status", f"#{rec.pk}: {rec.status} -> {new}")
        rec.status = new
        rec.save()
        if request.POST.get("ajax") == "1":
            nxt = _allowed_transitions(request.user, rec) if can_update_recommendation(request.user, rec) else []
            return JsonResponse({"ok": True, "status": rec.get_status_display(),
                                 "choices": [[s_, dict(Recommendation.STATUS_CHOICES)[s_]] for s_ in nxt],
                                 "when": timezone.localtime().strftime("%d %b %Y %H:%M"),
                                 "by": request.user.get_full_name() or request.user.username})
        messages.success(request, "Status updated.")
        return redirect("recommendation_detail", pk=rec.pk)
    if form is not None and request.method == "POST" and request.POST.get("ajax") == "1":
        problems = [f"{form.fields[n].label or n}: {' '.join(e)}" if n in form.fields else " ".join(e)
                    for n, e in form.errors.items()]
        return JsonResponse({"ok": False, "message": "The update was not accepted.", "problems": problems}, status=400)
    return render(request, "tracker/recommendation_detail.html", {"rec": rec, "form": form,
                                                                   "updates": rec.updates.select_related("updated_by")})


# ------------------------------------------------------------------ follow-through
@roles_required(*ALL_STAFF)
def followthrough_list(request):
    items = FollowThrough.objects.select_related("evaluation__school").filter(
        evaluation__in=visible_evaluations(request.user))
    return render(request, "tracker/followthrough_list.html", {"items": items, "today": timezone.localdate()})


@roles_required(Profile.LEAD)
def followthrough_add(request, eval_pk):
    ev = get_object_or_404(visible_evaluations(request.user).distinct(), pk=eval_pk, status=Evaluation.APPROVED)
    form = f.FollowThroughForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        ft = form.save(commit=False)
        ft.evaluation = ev
        ft.save()
        log(request.user, "Scheduled follow-through", str(ev))
        return redirect("followthrough_detail", pk=ft.pk)
    return render(request, "tracker/form.html", {"form": form, "title": f"Schedule follow-through: {ev.school}"})


@roles_required(*ALL_STAFF)
def followthrough_pdf(request, pk):
    ft = get_object_or_404(FollowThrough, pk=pk, evaluation__in=visible_evaluations(request.user))
    resp = HttpResponse(build_follow_through_report(ft), content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="followthrough_{ft.evaluation.school.pk}_{ft.pk}.pdf"'
    log(request.user, "Generated follow-through PDF", str(ft.evaluation))
    return resp


@roles_required(*ALL_STAFF)
def followthrough_detail(request, pk):
    """Form 05: the follow-through evaluation of one school."""
    ft = get_object_or_404(FollowThrough.objects.select_related("evaluation__school", "lead_evaluator"),
                           pk=pk, evaluation__in=visible_evaluations(request.user))
    editable = can_edit_follow_through(request.user, ft)
    if editable:
        services.ensure_follow_through_rows(ft)
    form = f.FollowThroughVisitForm(request.POST or None, instance=ft) if editable else None
    errors = []
    if request.method == "POST":
        if not editable:
            raise PermissionDenied
        if form.is_valid():
            form.save()
            try:
                warnings = services.save_follow_through_items(ft, request.POST, strict=not is_background(request))
            except services.InvalidFigures as bad:
                if is_autosave(request):
                    return autosave_invalid(message="Some figures need correcting, so nothing was saved yet.", problems=bad.problems)
                for p in bad.problems:
                    messages.error(request, p)
                return redirect("followthrough_detail", pk=ft.pk)
            if is_autosave(request):
                return autosave_saved(request, "Saved follow-through", str(ft.evaluation), warnings)
            for warning in warnings:
                messages.warning(request, warning)
            if "close" in request.POST:
                if not can_close_follow_through(request.user, ft):
                    raise PermissionDenied
                errors = services.close_follow_through(ft, request.user)
                if not errors:
                    messages.success(request, "Follow-through closed.")
                    return redirect("followthrough_detail", pk=ft.pk)
            else:
                log(request.user, "Saved follow-through", str(ft.evaluation))
                messages.success(request, "Follow-through saved.")
                return redirect("followthrough_detail", pk=ft.pk)
        elif is_autosave(request):
            return autosave_invalid(form)
    return render(request, "tracker/followthrough_form.html", {
        "ft": ft, "ev": ft.evaluation, "form": form, "editable": editable, "errors": errors,
        "can_close": can_close_follow_through(request.user, ft), "status_choices": Recommendation.STATUS_CHOICES,
        "items": ft.items.select_related("recommendation__aspect"),
        "learner_groups": services.headcount_groups(ft.enrolment.all()),
        "staff_groups": services.headcount_groups(ft.staff.all())})


# ------------------------------------------------------------------ summary and audit
@roles_required(*ALL_STAFF)
def summary(request):
    recs = Recommendation.objects.all()
    today = timezone.localdate()
    by_status = {label: recs.filter(status=key).count() for key, label in Recommendation.STATUS_CHOICES}
    by_status["Overdue (open or in progress, past due)"] = recs.filter(status__in=["open", "in_progress"], due_date__lt=today).count()
    by_lga = []
    for lga in School.objects.order_by("lga").values_list("lga", flat=True).distinct():
        r = recs.filter(evaluation__school__lga=lga)
        total = r.count()
        closed = r.filter(status="verified").count()
        by_lga.append({"lga": lga, "total": total, "closed": closed,
                       "overdue": r.filter(status__in=["open", "in_progress"], due_date__lt=today).count(),
                       "pct": round(100 * closed / total) if total else 0})
    by_school = (School.objects.annotate(total=Count("evaluations__recommendations")).filter(total__gt=0).order_by("-total"))
    return render(request, "tracker/summary.html", {"by_status": by_status, "by_lga": by_lga, "by_school": by_school,
                                                    "total": recs.count(), "grades": analytics.grade_distribution(),
                                                    "aspect_averages": analytics.aspect_averages(),
                                                    "ft_counts": analytics.follow_through_counts()})


@roles_required(Profile.ADMIN, Profile.SUPERVISOR)
def audit_log(request):
    return render(request, "tracker/audit_log.html", {"entries": AuditLog.objects.select_related("user")[:300]})


# ------------------------------------------------------------------ user management (administrator only)
@roles_required(Profile.ADMIN)
def user_list(request):
    users = get_user_model().objects.select_related("profile", "profile__school").order_by("username")
    return render(request, "tracker/user_list.html", {"users": users})


@roles_required(Profile.ADMIN)
def user_form(request, pk=None):
    User = get_user_model()
    target = get_object_or_404(User, pk=pk) if pk else None
    if target is None:
        form = UserCreateForm(request.POST or None)
        title = "Add a user"
    else:
        prof = getattr(target, "profile", None)
        initial = {"first_name": target.first_name, "last_name": target.last_name, "is_active": target.is_active,
                   "role": prof.role if prof else Profile.ADMIN if target.is_superuser else Profile.EVALUATOR,
                   "school": prof.school if prof else None}
        form = UserEditForm(request.POST or None, initial=initial, user=target, editing_self=target == request.user)
        title = f"Edit {target.username}"
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        log(request.user, "Created user" if target is None else "Edited user", saved.username)
        messages.success(request, f"{saved.username} saved.")
        return redirect("user_list")
    return render(request, "tracker/form.html", {"form": form, "title": title})


@roles_required(Profile.ADMIN)
def user_reset_password(request, pk):
    target = get_object_or_404(get_user_model(), pk=pk)
    form = AdminResetPasswordForm(request.POST or None, user=target)
    if request.method == "POST" and form.is_valid():
        form.save()
        log(request.user, "Reset password", target.username)
        messages.success(request, f"New password set for {target.username}. Give it to them in person.")
        return redirect("user_list")
    return render(request, "tracker/form.html", {"form": form, "title": f"Reset password for {target.username}"})


class ChangePasswordView(PasswordChangeView):
    """Everyone may change their own password. A person given a temporary password is sent here first and
    cannot use anything else until they choose their own."""
    template_name = "tracker/form.html"
    success_url = "/"
    form_class = NewPasswordChangeForm

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["title"] = "Choose your own password" if self.request.user.profile.must_change_password else "Change my password"
        if self.request.user.profile.must_change_password:
            ctx["note"] = "You are using a temporary password. Please choose your own to continue."
        return ctx

    def form_valid(self, form):
        response = super().form_valid(form)
        Profile.objects.filter(user=self.request.user).update(must_change_password=False)
        log(self.request.user, "Changed own password", self.request.user.username)
        messages.success(self.request, "Your password has been changed.")
        return response
