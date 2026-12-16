"""SERVICE LAYER: the business rules of the system.

MODULARIZATION / SEPARATION OF CONCERNS
    views.py     handles requests and responses only (who is asking, which page to show).
    services.py  holds the rules (what must be true before a report is submitted, what happens on approval).
    models.py    holds the data and the rules that belong to a single record.
Keeping the rules here means they can be tested without a browser and reused by any screen.
"""
from datetime import date, timedelta

from django.db import transaction

from . import instruments as ins
from .grading import average, average_to_grade, grade_name
from .models import (Aspect, AspectGrade, EnrolmentRecord, Evaluation, ExternalEvaluator, FollowThrough,
                     FollowThroughItem, HeadcountRecord, Indicator, IndicatorRating, LessonIndicator,
                     LessonObservation, LessonRating, RecordCheck, RecordItem, Recommendation, StaffRecord, log)

FOLLOW_THROUGH_AFTER = timedelta(days=183)   # about six months after the evaluation (FME, 2016)


def to_grade(value):
    """Turn a posted value into a 1-5 grade, or None when blank or invalid."""
    try:
        v = int(value)
    except (TypeError, ValueError):
        return None
    return v if 1 <= v <= 5 else None


# ------------------------------------------------------------------ preparing an evaluation
@transaction.atomic
def ensure_rows(ev):
    """Create every blank row an evaluation needs (Aspect grades, 75 indicator ratings, 34 record checks,
    enrolment and staff tables). Safe to call again: it only adds what is missing, so evaluations created
    before a new form was added are upgraded automatically."""
    have = set(ev.grades.values_list("aspect_id", flat=True))
    AspectGrade.objects.bulk_create([AspectGrade(evaluation=ev, aspect=a) for a in Aspect.objects.all()
                                     if a.pk not in have])

    have = set(ev.indicator_ratings.values_list("indicator_id", flat=True))
    IndicatorRating.objects.bulk_create([IndicatorRating(evaluation=ev, indicator=i) for i in Indicator.objects.all()
                                         if i.pk not in have])

    have = set(ev.record_checks.values_list("item_id", flat=True))
    RecordCheck.objects.bulk_create([RecordCheck(evaluation=ev, item=i) for i in RecordItem.objects.all()
                                     if i.pk not in have])

    if not ev.enrolment.exists():
        EnrolmentRecord.objects.bulk_create(enrolment_rows(evaluation=ev))
    if not ev.staff.exists():
        StaffRecord.objects.bulk_create(staff_rows(evaluation=ev))


def enrolment_rows(**owner):
    """Blank class rows for JSS 1 to SS 3 (the system is for secondary schools). `owner` is evaluation=... or follow_through=...
    (REUSABILITY: Form 04 and Form 05 share this one function)."""
    rows = []
    for level, _label, classes in ins.ENROLMENT_LEVELS:
        for order, name in enumerate(classes):
            rows.append(EnrolmentRecord(level=level, class_name=name, order=order, **owner))
    return rows


def staff_rows(**owner):
    rows = []
    for level, _label, _classes in ins.ENROLMENT_LEVELS:
        for order, category in enumerate(ins.STAFF_CATEGORIES):
            rows.append(StaffRecord(level=level, category=category, order=order, **owner))
    return rows


def start_evaluation(ev):
    ensure_rows(ev)
    log(ev.lead_evaluator, "Created evaluation", str(ev))


# ------------------------------------------------------------------ Form 03 screen data
def lesson_hint(ev):
    """Average of every lesson-observation rating in this evaluation, shown as a HINT for Aspect 3."""
    ratings = list(LessonRating.objects.filter(observation__evaluation=ev).values_list("rating", flat=True))
    return {"lessons": ev.lesson_observations.count(), "average": average(ratings),
            "grade": average_to_grade(ratings), "name": grade_name(average_to_grade(ratings))}


def aspect_blocks(ev):
    """Everything the screen needs for each Aspect: its grade record, its indicator rows and the suggestion."""
    ratings = {r.indicator_id: r.rating for r in ev.indicator_ratings.all()}
    hint = lesson_hint(ev)
    blocks = []
    for g in ev.grades.select_related("aspect"):
        rows = [{"name": f"ind_{i.pk}", "numeral": i.numeral, "text": i.text, "value": ratings.get(i.pk)}
                for i in g.aspect.indicators.all()]
        values = [r["value"] for r in rows]
        suggested = average_to_grade(values)
        blocks.append({
            "grade": g, "stem": ins.ASPECT_STEMS.get(g.aspect.number, ""), "rows": rows,
            "rated": sum(1 for v in values if v), "total": len(rows),
            "suggested": suggested, "suggested_name": grade_name(suggested), "average": average(values),
            "lesson_hint": hint if g.aspect.number == 3 and hint["lessons"] else None,
        })
    return blocks


# ------------------------------------------------------------------ saving Form 03
@transaction.atomic
def save_form03(ev, post):
    """Store the indicator ratings, the Aspect boxes and the external evaluators from one posted form."""
    ratings = list(ev.indicator_ratings.all())
    for r in ratings:
        r.rating = to_grade(post.get(f"ind_{r.indicator_id}"))
    IndicatorRating.objects.bulk_update(ratings, ["rating"])

    grades = list(ev.grades.select_related("aspect"))
    for g in grades:
        n = g.aspect.number
        g.grade = to_grade(post.get(f"grade_{n}"))
        g.strengths = post.get(f"strengths_{n}", "").strip()
        g.areas_for_improvement = post.get(f"improve_{n}", "").strip()
        g.follow_up_actions = post.get(f"follow_{n}", "").strip()
    AspectGrade.objects.bulk_update(grades, ["grade", "strengths", "areas_for_improvement", "follow_up_actions"])

    ev.external_evaluators.all().delete()
    ExternalEvaluator.objects.bulk_create([
        ExternalEvaluator(evaluation=ev, name=post[k].strip(), organisation=post.get(k.replace("name", "org"), "").strip())
        for k in sorted((k for k in post if k.startswith("ext_name_")), key=lambda k: int(k.rsplit("_", 1)[1]))
        if post[k].strip()])


def submission_errors(ev):
    """Everything that must be complete before the report can go to the QA Readers."""
    errors = []
    unrated = {}
    for r in ev.indicator_ratings.select_related("indicator__aspect").filter(rating__isnull=True):
        unrated[r.indicator.aspect.number] = unrated.get(r.indicator.aspect.number, 0) + 1
    for g in ev.grades.select_related("aspect"):
        n, name = g.aspect.number, g.aspect.name
        if unrated.get(n):
            errors.append(f"Aspect {n} ({name}): {unrated[n]} indicator(s) not yet rated.")
        if g.grade is None:
            errors.append(f"Aspect {n} ({name}): choose the summary judgement grade.")
        if not (g.strengths or g.areas_for_improvement):
            errors.append(f"Aspect {n} ({name}): write the strengths or the areas for improvement.")
    if ev.overall_grade is None:
        errors.append("Give the overall effectiveness grade (1.8).")
    # Form 02 (school records) is filled in by the lead with Form 03, so both are required.
    # Forms 01 and 04 are done by other evaluators; they appear in the report when filled but do not block submission.
    unchecked = ev.record_checks.filter(available__isnull=True).count()
    if unchecked:
        errors.append(f"Form 02: {unchecked} school record(s) not yet marked available or not available.")
    return errors


# ------------------------------------------------------------------ Form 01: lesson observations
def next_observation_no(ev):
    last = ev.lesson_observations.order_by("-observation_no").values_list("observation_no", flat=True).first()
    return (last or 0) + 1


def lesson_groups(obs=None):
    """The 35 Form 01 indicators grouped by content area, with the current rating of each.
    `obs` is None while a new lesson is being filled in for the first time."""
    ratings = {r.indicator_id: r.rating for r in obs.ratings.all()} if obs and obs.pk else {}
    groups = []
    for ind in LessonIndicator.objects.all():
        if not groups or groups[-1]["area"] != ind.content_area:
            groups.append({"area": ind.content_area, "rows": []})
        groups[-1]["rows"].append({"name": f"les_{ind.pk}", "numeral": ind.number, "text": ind.text,
                                   "value": ratings.get(ind.pk)})
    return groups


@transaction.atomic
def save_lesson(obs, post):
    """Store the 35 ratings of one lesson observation (creating any missing rows first)."""
    have = set(obs.ratings.values_list("indicator_id", flat=True))
    LessonRating.objects.bulk_create([LessonRating(observation=obs, indicator=i) for i in LessonIndicator.objects.all()
                                      if i.pk not in have])
    rows = list(obs.ratings.all())
    for r in rows:
        r.rating = to_grade(post.get(f"les_{r.indicator_id}"))
    LessonRating.objects.bulk_update(rows, ["rating"])


# ------------------------------------------------------------------ Form 02: school records
def _yes_no(value):
    """'1' -> True, '0' -> False, anything else -> not answered."""
    return {"1": True, "0": False}.get(value)


def record_sections(ev):
    """The two Form 02 lists (statutory, non-statutory) with each record's current answers."""
    sections = []
    for key, title in ((RecordItem.STATUTORY, "A. Statutory records"), (RecordItem.NON_STATUTORY, "B. Non-statutory records")):
        sections.append({"title": title, "rows": [c for c in ev.record_checks.select_related("item")
                                                  if c.item.category == key]})
    return sections


@transaction.atomic
def save_records(ev, post):
    checks = list(ev.record_checks.all())
    for c in checks:
        c.available = _yes_no(post.get(f"rec_{c.pk}_avail"))
        c.up_to_date = _yes_no(post.get(f"rec_{c.pk}_upd"))
        c.remark = post.get(f"rec_{c.pk}_remark", "").strip()[:250]
    RecordCheck.objects.bulk_update(checks, ["available", "up_to_date", "remark"])
    ev.records_observation = post.get("records_observation", "").strip()
    ev.records_recommendation = post.get("records_recommendation", "").strip()
    ev.save(update_fields=["records_observation", "records_recommendation"])


# ------------------------------------------------------------------ Form 04 and Form 05: headcounts
HEADCOUNT_FIELDS = (("enrolled_male", "em"), ("enrolled_female", "ef"), ("attended_male", "am"), ("attended_female", "af"))
LEVEL_TITLES = dict(HeadcountRecord.LEVEL_CHOICES)


def to_count(value):
    """A whole number of 0 or more, or None when blank or invalid."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return n if n >= 0 else None


def headcount_groups(rows):
    """REUSABILITY + POLYMORPHISM: this one function prepares enrolment rows AND staff rows for display.
    It only uses what every HeadcountRecord offers (label, the four counts, the totals), so it does not care
    which kind of row it is given."""
    groups = {}
    for r in rows:
        g = groups.setdefault(r.level, {"title": LEVEL_TITLES[r.level], "rows": [], "totals": [0, 0, 0, 0, 0, 0]})
        g["rows"].append({"pk": r.pk, "label": r.label, "em": r.enrolled_male, "ef": r.enrolled_female,
                          "et": r.enrolled_total, "am": r.attended_male, "af": r.attended_female, "at": r.attended_total})
        for i, v in enumerate((r.enrolled_male, r.enrolled_female, r.enrolled_total,
                               r.attended_male, r.attended_female, r.attended_total)):
            g["totals"][i] += v or 0
    return list(groups.values())


MAX_COUNT = 20000
FIELD_WORDS = {"em": "Enrolled (male)", "ef": "Enrolled (female)", "am": "Attended (male)", "af": "Attended (female)"}


class InvalidFigures(ValueError):
    """Some numbers on a headcount table cannot be accepted. Nothing is saved; `problems` says why, in plain words."""

    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = list(problems)


def parse_count(raw):
    """(value, problem). Blank is allowed (the figure is not known yet). Otherwise a whole number 0 to 20,000:
    no letters, decimals, minus signs or spaces inside the number."""
    text = "" if raw is None else str(raw).strip()
    if text == "":
        return None, None
    if not text.isascii() or not text.isdigit() or int(text) > MAX_COUNT:
        return None, f"please type a whole number from 0 to {MAX_COUNT:,} (no letters, decimals or minus signs)"
    return int(text), None


def headcount_problems(rows, post, prefix, check_attended=True):
    """Everything wrong with the figures posted for these rows. Attended can never be more than enrolled
    (checked for males and for females). While someone is still typing (background saving) the attended check
    is skipped so half-finished rows are not rejected; it is applied when they press Save."""
    problems = []
    for r in rows:
        values = {}
        for _field, suffix in HEADCOUNT_FIELDS:
            values[suffix], problem = parse_count(post.get(f"{prefix}_{r.pk}_{suffix}"))
            if problem:
                problems.append(f"{r.label}, {FIELD_WORDS[suffix]}: {problem}.")
        if check_attended:
            for sex, word in (("m", "male"), ("f", "female")):
                enrolled, attended = values["e" + sex] or 0, values["a" + sex]
                if attended is not None and attended > enrolled:
                    problems.append(f"{r.label}: {word} attended ({attended}) is more than {word} enrolled ({enrolled}). "
                                    "Please correct one of the two figures.")
    return problems


def check_headcounts(post, tables, strict=True):
    """Validate several tables (rows, prefix) BEFORE anything is written, so a mistake never saves half the work."""
    problems = []
    for rows, prefix in tables:
        problems += headcount_problems(list(rows), post, prefix, check_attended=strict)
    if problems:
        raise InvalidFigures(problems)


@transaction.atomic
def save_headcount(rows, post, prefix):
    """Store the four counts of every row from a posted form (already checked by check_headcounts).
    Used for enrolment (prefix 'enr') and staff ('stf') alike, and again by the follow-through form."""
    rows = list(rows)
    for r in rows:
        for field, suffix in HEADCOUNT_FIELDS:
            setattr(r, field, parse_count(post.get(f"{prefix}_{r.pk}_{suffix}"))[0])
    if rows:
        type(rows[0]).objects.bulk_update(rows, [f for f, _ in HEADCOUNT_FIELDS])


@transaction.atomic
def save_enrolment(ev, post, strict=True):
    check_headcounts(post, [(ev.enrolment.all(), "enr"), (ev.staff.all(), "stf")], strict)
    save_headcount(ev.enrolment.all(), post, "enr")
    save_headcount(ev.staff.all(), post, "stf")
    ev.enrolment_comments = post.get("enrolment_comments", "").strip()
    ev.enrolment_recommendation = post.get("enrolment_recommendation", "").strip()
    ev.save(update_fields=["enrolment_comments", "enrolment_recommendation"])
    return []


# ------------------------------------------------------------------ the approval workflow
def submit_evaluation(ev, user):
    ev.status = Evaluation.SUBMITTED
    ev.save(update_fields=["status"])
    log(user, "Submitted evaluation for review", str(ev))


def open_follow_through(ev, planned_date=None):
    """Schedule the follow-through visit for an approved evaluation (once only)."""
    if ev.follow_throughs.exists():
        return None
    return FollowThrough.objects.create(evaluation=ev, planned_date=planned_date or ev.visit_date + FOLLOW_THROUGH_AFTER)


def review_evaluation(ev, user, decision, comment=""):
    """A QA Reader approves or returns a submitted evaluation.
    Raises ValueError for an unknown decision or a return without a comment."""
    comment = (comment or "").strip()
    if decision == "approve":
        ev.status = Evaluation.APPROVED
        if ev.needs_follow_through():
            open_follow_through(ev)
        log(user, "Reader approved evaluation", str(ev))
    elif decision == "return":
        if not comment:
            raise ValueError("Add a comment explaining what must change.")
        ev.status = Evaluation.RETURNED
        log(user, "Reader returned evaluation", str(ev))
    else:
        raise ValueError("Unknown decision.")
    ev.reviewer_comment = comment
    ev.save(update_fields=["status", "reviewer_comment"])


# ------------------------------------------------------------------ Form 05: follow-through evaluation
@transaction.atomic
def ensure_follow_through_rows(ft):
    """Prepare a follow-through for filling in. Every recommendation of the previous evaluation becomes one
    'observation' (so nothing is retyped), and blank enrolment and staff tables are created.
    Safe to repeat: recommendations added later are picked up, nothing is duplicated."""
    have = set(ft.items.values_list("recommendation_id", flat=True))
    FollowThroughItem.objects.bulk_create([
        FollowThroughItem(follow_through=ft, recommendation=r, status_at_visit=r.status)
        for r in ft.evaluation.recommendations.all() if r.pk not in have])
    if not ft.enrolment.exists():
        EnrolmentRecord.objects.bulk_create(enrolment_rows(follow_through=ft))     # shared with Form 04
    if not ft.staff.exists():
        StaffRecord.objects.bulk_create(staff_rows(follow_through=ft))
    changed = []
    if not ft.lead_evaluator_id:
        ft.lead_evaluator = ft.evaluation.lead_evaluator
        changed.append("lead_evaluator")
    if not ft.present_date:
        ft.present_date = date.today()
        changed.append("present_date")
    if changed:
        ft.save(update_fields=changed)


@transaction.atomic
def save_follow_through_items(ft, post, strict=True):
    """Store the action taken and the status found at the visit for each observation, then the headcounts."""
    check_headcounts(post, [(ft.enrolment.all(), "enr"), (ft.staff.all(), "stf")], strict)
    valid = {key for key, _label in Recommendation.STATUS_CHOICES}
    items = list(ft.items.all())
    for item in items:
        item.action_taken = post.get(f"item_{item.pk}_action", "").strip()
        status = post.get(f"item_{item.pk}_status", "")
        item.status_at_visit = status if status in valid else ""
    FollowThroughItem.objects.bulk_update(items, ["action_taken", "status_at_visit"])
    save_headcount(ft.enrolment.all(), post, "enr")          # the same function Form 04 uses
    save_headcount(ft.staff.all(), post, "stf")
    return []


def follow_through_errors(ft):
    """What must be complete before the lead evaluator can close the follow-through."""
    errors = []
    if not ft.present_date:
        errors.append("Enter the date of the present evaluation.")
    missing = ft.items.filter(action_taken="", status_at_visit="").count()
    if missing:
        errors.append(f"{missing} observation(s) have no action taken and no status recorded.")
    if not ft.lead_comments.strip():
        errors.append("Write the comments of the lead evaluator.")
    return errors


def close_follow_through(ft, user):
    """Close a follow-through. Returns the list of problems; an empty list means it was closed."""
    errors = follow_through_errors(ft)
    if errors:
        return errors
    ft.completed = True
    ft.closed_on = date.today()
    ft.outcome_note = ft.lead_comments
    ft.lead_evaluator = ft.lead_evaluator or user
    ft.save()
    log(user, "Closed follow-through", str(ft.evaluation))
    return []


# ------------------------------------------------------------------ "Continue where you stopped"
def unfinished_work(user, limit=6):
    """The unfinished forms of this user, newest first, for the dashboard card.

    Each item says what is unfinished, how far it has got, and where the Continue button goes.
    Only drafts and returned reports the user may edit, and follow-throughs still open, are listed."""
    from django.urls import reverse
    from .models import Evaluation, FollowThrough, IndicatorRating
    from .permissions import can_edit_evaluation, can_edit_lead_forms, can_edit_follow_through, visible_evaluations
    items = []
    drafts = visible_evaluations(user).filter(status__in=[Evaluation.DRAFT, Evaluation.RETURNED]).select_related("school").distinct()
    for ev in drafts.order_by("-pk"):
        if not can_edit_evaluation(user, ev):
            continue
        parts = []
        if can_edit_lead_forms(user, ev):
            rated = IndicatorRating.objects.filter(evaluation=ev).exclude(rating=None).count()
            parts += [f"Form 03: {rated} of 75 indicators rated", f"Form 02: {ev.records_checked} of 34 records"]
        parts += [f"Form 01: {ev.lessons_observed} lesson(s)", f"Form 04: {ev.classes_filled} class(es)"]
        items.append({"title": ev.school.name, "kind": "Evaluation" + (" (returned)" if ev.status == Evaluation.RETURNED else ""),
                      "progress": " · ".join(parts), "url": reverse("evaluation_detail", args=[ev.pk])})
    fts = FollowThrough.objects.filter(evaluation__in=visible_evaluations(user), completed=False,
                                       present_date__isnull=False).select_related("evaluation__school")
    for ft in fts:
        if can_edit_follow_through(user, ft):
            items.append({"title": ft.evaluation.school.name, "kind": "Follow-through (Form 05)",
                          "progress": f"Visit date {ft.present_date:%d %b %Y}, not yet closed",
                          "url": reverse("followthrough_detail", args=[ft.pk])})
    return items[:limit]
