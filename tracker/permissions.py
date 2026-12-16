from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from .models import Evaluation, Profile


def role_of(user):
    if not user.is_authenticated:
        return None
    if hasattr(user, "profile"):
        return user.profile.role
    return Profile.ADMIN if user.is_superuser else None


def roles_required(*roles):
    def deco(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            if role_of(request.user) not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapper
    return deco


def visible_evaluations(user):
    """Which evaluations a user may see (role-based access control)."""
    role = role_of(user)
    qs = Evaluation.objects.select_related("school", "lead_evaluator")
    if role in (Profile.ADMIN, Profile.SUPERVISOR):
        return qs
    if role in (Profile.LEAD, Profile.EVALUATOR):
        return qs.filter(lead_evaluator=user) | qs.filter(team=user)
    if role == Profile.READER:
        return qs.exclude(status=Evaluation.DRAFT)
    if role == Profile.HEAD and user.profile.school_id:
        return qs.filter(school_id=user.profile.school_id, status=Evaluation.APPROVED)
    return qs.none()


def can_edit_evaluation(user, evaluation):
    role = role_of(user)
    if role not in (Profile.LEAD, Profile.EVALUATOR):
        return False
    on_team = evaluation.lead_evaluator_id == user.id or evaluation.team.filter(pk=user.pk).exists()
    return on_team and evaluation.status in (Evaluation.DRAFT, Evaluation.RETURNED)


def is_visit_lead(user, evaluation):
    """The lead is chosen for each visit, so it can change between visits whatever the person's account role."""
    return evaluation.lead_evaluator_id == user.id


def can_view_lead_forms(user, evaluation):
    """Form 03 (the 7 Aspects) and Form 02 (school records) belong to the lead of the visit.
    Other evaluators on the team do not see them. QA staff and the administrator see everything;
    a school head sees the approved report only (never the records form, see views)."""
    role = role_of(user)
    if role in (Profile.ADMIN, Profile.SUPERVISOR, Profile.READER, Profile.HEAD):
        return True
    return role in (Profile.LEAD, Profile.EVALUATOR) and is_visit_lead(user, evaluation)


def can_edit_lead_forms(user, evaluation):
    return is_visit_lead(user, evaluation) and can_edit_evaluation(user, evaluation)


def can_manage_recommendations(user, evaluation):
    role = role_of(user)
    if role not in (Profile.LEAD, Profile.EVALUATOR):
        return False
    return evaluation.lead_evaluator_id == user.id or evaluation.team.filter(pk=user.pk).exists()


def can_update_recommendation(user, rec):
    """School heads move their own school's items forward; QA staff verify or send back."""
    role = role_of(user)
    if role == Profile.HEAD:
        return user.profile.school_id == rec.evaluation.school_id
    return role in (Profile.LEAD, Profile.EVALUATOR, Profile.SUPERVISOR)


def can_edit_follow_through(user, ft):
    """Evaluators on the original team fill in the follow-through until it is closed."""
    role = role_of(user)
    if role not in (Profile.LEAD, Profile.EVALUATOR) or ft.completed:
        return False
    ev = ft.evaluation
    return ev.lead_evaluator_id == user.id or ev.team.filter(pk=user.pk).exists()


def can_close_follow_through(user, ft):
    """Only the lead evaluator closes a follow-through (it does not go to a QA Reader)."""
    return role_of(user) == Profile.LEAD and can_edit_follow_through(user, ft)
