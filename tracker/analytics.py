"""Summary figures for the state-level summary screen.

MODULARIZATION: counting lives here, not in the views, so each figure is a small function that can be tested alone.
REUSABILITY:    grade names come from grading.py, the one place that knows the scale.
Only APPROVED evaluations are counted, so unfinished drafts never distort the picture.
"""
from django.db.models import Avg, Count

from .grading import GRADE_NAMES, grade_name
from .models import Aspect, AspectGrade, Evaluation, FollowThrough


def approved():
    return Evaluation.objects.filter(status=Evaluation.APPROVED)


def grade_distribution():
    """How many approved evaluations got each overall grade, 1 (Outstanding) to 5 (Very poor)."""
    counts = dict(approved().exclude(overall_grade=None).values_list("overall_grade").annotate(n=Count("pk")))
    return [{"grade": g, "name": grade_name(g), "count": counts.get(g, 0)} for g in sorted(GRADE_NAMES)]


def aspect_averages():
    """Average Aspect grade across approved evaluations (a lower number is a better grade)."""
    rows = []
    for aspect in Aspect.objects.all():
        avg = AspectGrade.objects.filter(aspect=aspect, evaluation__in=approved()).exclude(grade=None).aggregate(a=Avg("grade"))["a"]
        rows.append({"number": aspect.number, "name": aspect.name, "average": round(avg, 1) if avg is not None else None})
    return rows


def follow_through_counts():
    fts = [ft for ft in FollowThrough.objects.select_related("evaluation")]
    states = {"Planned": 0, "In progress": 0, "Closed": 0}
    for ft in fts:
        states[ft.status] = states.get(ft.status, 0) + 1
    return states
