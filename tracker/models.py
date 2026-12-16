from datetime import date

from django.conf import settings
from django.db import models
from django.utils import timezone

# REUSABILITY / MODULARIZATION: the grading scale lives in grading.py and is imported, not copied.
from .grading import (FOLLOW_THROUGH_FROM_GRADE, GRADE_CHOICES, GRADE_NAMES, average, average_to_grade,
                      grade_name)


# ---------------------------------------------------------------- abstract base classes
class RatedRow(models.Model):
    """INHERITANCE + REUSABILITY: a row that carries one 1-5 rating.
    IndicatorRating (Form 03) and LessonRating (Form 01) both inherit it, so the rating field and the
    way a rating is turned into a name are written only once."""
    rating = models.PositiveSmallIntegerField(choices=GRADE_CHOICES, null=True, blank=True)

    class Meta:
        abstract = True

    @property
    def rating_name(self):
        return grade_name(self.rating)


class HeadcountRecord(models.Model):
    """INHERITANCE + ENCAPSULATION: male/female counts for enrolled and attended people.
    The totals are calculated INSIDE the class, so no other code repeats the arithmetic.
    Inherited by EnrolmentRecord (learners per class) and StaffRecord (staff per category)."""
    LEVEL_CHOICES = [("ecd", "Nursery (ECD)"), ("primary", "Primary"), ("secondary", "JSS and SS")]

    level = models.CharField(max_length=10, choices=LEVEL_CHOICES)
    order = models.PositiveSmallIntegerField(default=0)
    enrolled_male = models.PositiveIntegerField(null=True, blank=True)
    enrolled_female = models.PositiveIntegerField(null=True, blank=True)
    attended_male = models.PositiveIntegerField(null=True, blank=True)
    attended_female = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        abstract = True
        ordering = ["level", "order"]

    @property
    def enrolled_total(self):
        return (self.enrolled_male or 0) + (self.enrolled_female or 0)

    @property
    def attended_total(self):
        return (self.attended_male or 0) + (self.attended_female or 0)

    @property
    def label(self):
        """POLYMORPHISM: each subclass answers 'what is this row called?' in its own way."""
        raise NotImplementedError

# The seven Aspects of the Evaluation Schedule (FME, 2016)
ASPECTS = [
    (1, "Achievements and standards", "Learners' results, progress and attainment across subjects and grade levels"),
    (2, "Learners' personal values, skills and participation", "Attitudes, attendance, behaviour, enjoyment and involvement"),
    (3, "Teaching and learning", "Quality of teaching, lesson planning, assessment and learner progress"),
    (4, "Curriculum and other activities", "Match of the curriculum to learners' needs; range of activities"),
    (5, "Care, guidance and safety", "Welfare, guidance, safeguarding and health and safety"),
    (6, "Learning environment", "Classrooms, facilities, resources and the school setting"),
    (7, "Effectiveness of leadership and management", "Vision, school improvement planning, staff and community links"),
]


class School(models.Model):
    """School profile. Fields follow the School Profile section of Form 03 and the header of Forms 02, 04, 05."""
    LOCATION_CHOICES = [("rural", "Rural"), ("urban", "Urban"), ("other", "Other")]
    LEVEL_CHOICES = [("pre_primary", "Pre-primary"), ("primary", "Primary"), ("jss", "Junior secondary"),
                     ("sss", "Senior secondary"), ("jss_sss", "Junior and senior secondary"),
                     ("nfe_basic", "NFE (Basic)"), ("nfe_post", "NFE (Post literacy)")]
    MODE_CHOICES = [("day", "Day"), ("boarding", "Boarding"), ("both", "Boarding and day")]
    SHIFT_CHOICES = [("morning", "Morning"), ("afternoon", "Afternoon"), ("shift", "Shift"),
                     ("evening", "Evening"), ("night", "Night")]
    SEX_CHOICES = [("co_ed", "Co-educational"), ("single_sex", "Single-sex")]
    OWNER_CHOICES = [("religious", "Religious body"), ("individual", "Individual"), ("cbo", "CBO"), ("ngo", "NGO"),
                     ("corporate", "Corporate organization"), ("foreign", "Other nationality school"),
                     ("other", "Other")]

    name = models.CharField(max_length=200, unique=True)
    lga = models.CharField("Local government area (LGA/Zone)", max_length=100)
    school_type = models.CharField("Ownership", max_length=20,
                                   choices=[("public", "Public"), ("private", "Private")], default="public")
    head_name = models.CharField("Head of school", max_length=150, blank=True)
    head_phone = models.CharField("Head's phone number", max_length=30, blank=True)
    # Form 03 school profile (all optional so existing records stay valid)
    school_code = models.CharField("School/centre code", max_length=30, blank=True)
    lgea_code = models.CharField("LGEA code", max_length=30, blank=True)
    year_established = models.PositiveSmallIntegerField(null=True, blank=True)
    location = models.CharField(max_length=10, choices=LOCATION_CHOICES, blank=True)
    address = models.CharField(max_length=250, blank=True)
    town_village = models.CharField("Town/village", max_length=100, blank=True)
    phone = models.CharField("School telephone", max_length=30, blank=True)
    email = models.EmailField(blank=True)
    private_owner = models.CharField("If private, belongs to", max_length=15, choices=OWNER_CHOICES, blank=True)
    level = models.CharField("School/centre level", max_length=15, choices=LEVEL_CHOICES, blank=True)
    operational_mode = models.CharField("Operational mode (a)", max_length=10, choices=MODE_CHOICES, blank=True)
    shift = models.CharField("Operational mode (b)", max_length=10, choices=SHIFT_CHOICES, blank=True)
    sex_type = models.CharField("Co-educational or single-sex", max_length=12, choices=SEX_CHOICES, blank=True)
    latitude = models.DecimalField("Coordinate (latitude)", max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField("Coordinate (longitude)", max_digits=9, decimal_places=6, null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Profile(models.Model):
    ADMIN, LEAD, EVALUATOR, READER, HEAD, SUPERVISOR = "admin", "lead", "evaluator", "reader", "head", "supervisor"
    ROLE_CHOICES = [
        (ADMIN, "Administrator"), (LEAD, "Lead evaluator"), (EVALUATOR, "Evaluator"),
        (READER, "QA Reader"), (HEAD, "School head"), (SUPERVISOR, "Supervisor"),
    ]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=15, choices=ROLE_CHOICES, default=EVALUATOR)
    school = models.ForeignKey(School, null=True, blank=True, on_delete=models.SET_NULL,
                               help_text="Only for school heads")
    must_change_password = models.BooleanField(default=False,
                                               help_text="Set when the administrator gives a temporary password")

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} ({self.get_role_display()})"


class Aspect(models.Model):
    number = models.PositiveSmallIntegerField(unique=True)
    name = models.CharField(max_length=120)
    key_issues = models.TextField(blank=True)

    class Meta:
        ordering = ["number"]

    def __str__(self):
        return f"{self.number}. {self.name}"


class Evaluation(models.Model):
    DRAFT, SUBMITTED, RETURNED, APPROVED = "draft", "submitted", "returned", "approved"
    STATUS_CHOICES = [(DRAFT, "Draft"), (SUBMITTED, "Submitted for review"),
                      (RETURNED, "Returned for changes"), (APPROVED, "Approved")]
    school = models.ForeignKey(School, on_delete=models.CASCADE, related_name="evaluations")
    visit_date = models.DateField(default=date.today)
    lead_evaluator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="led_evaluations")
    team = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="team_evaluations")
    overall_grade = models.PositiveSmallIntegerField(choices=GRADE_CHOICES, null=True, blank=True)
    summary = models.TextField("Summary of main findings", blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=DRAFT)
    reviewer_comment = models.TextField(blank=True)
    created = models.DateTimeField(auto_now_add=True)

    # Form 03 header and school profile figures (these change from visit to visit)
    term_session = models.CharField("Term or session", max_length=60, blank=True)
    phase_age = models.CharField("Phase/age of learners", max_length=60, blank=True)
    num_boys = models.PositiveIntegerField("Number of boys", null=True, blank=True)
    num_girls = models.PositiveIntegerField("Number of girls", null=True, blank=True)
    num_asst_heads = models.PositiveSmallIntegerField("No. of Asst. HT/VPs", null=True, blank=True)
    num_hods = models.PositiveSmallIntegerField("No. of HODs", null=True, blank=True)
    teachers_in_compound_m = models.PositiveSmallIntegerField("Teachers living in compound (male)", null=True, blank=True)
    teachers_in_compound_f = models.PositiveSmallIntegerField("Teachers living in compound (female)", null=True, blank=True)
    counsellors_m = models.PositiveSmallIntegerField("Guidance counsellors (male)", null=True, blank=True)
    counsellors_f = models.PositiveSmallIntegerField("Guidance counsellors (female)", null=True, blank=True)
    funding_sources = models.CharField("Source of funds", max_length=200, blank=True,
                                       help_text="Comma separated: Govt, PTA, Dev. Partners, NGOs, Old students, PPP, School community, SBMC")
    school_description = models.TextField("Description of the school", blank=True)
    does_well = models.TextField("What the school does well", blank=True)
    should_improve = models.TextField("What the school should do to improve", blank=True)
    # Form 02 and Form 04 closing sections
    records_observation = models.TextField("Form 02 observation", blank=True)
    records_recommendation = models.TextField("Form 02 recommendation", blank=True)
    enrolment_comments = models.TextField("Form 04 observation/comments", blank=True)
    enrolment_recommendation = models.TextField("Form 04 recommendation", blank=True)

    class Meta:
        ordering = ["-visit_date", "-id"]

    def __str__(self):
        return f"{self.school} - {self.visit_date:%d %b %Y}"

    @property
    def total_learners(self):
        if self.num_boys is None and self.num_girls is None:
            return None
        return (self.num_boys or 0) + (self.num_girls or 0)

    @property
    def lessons_observed(self):
        return self.lesson_observations.count()

    @property
    def records_checked(self):
        """How many of the 34 school records have been marked available or not available."""
        return self.record_checks.filter(available__isnull=False).count()

    @property
    def classes_filled(self):
        """How many class rows of Form 04 have at least one enrolment figure."""
        return self.enrolment.filter(models.Q(enrolled_male__isnull=False) | models.Q(enrolled_female__isnull=False)).count()

    @property
    def overall_name(self):
        return GRADE_NAMES.get(self.overall_grade, "Not graded")

    def needs_follow_through(self):
        """ENCAPSULATION: the follow-through rule belongs to the Evaluation itself (FME, 2016)."""
        return self.overall_grade is not None and self.overall_grade >= FOLLOW_THROUGH_FROM_GRADE


class ExternalEvaluator(models.Model):
    """Names printed at the end of Form 03 (typed in; signing is done on the printed report)."""
    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name="external_evaluators")
    name = models.CharField(max_length=150)
    organisation = models.CharField(max_length=150, blank=True)

    def __str__(self):
        return f"{self.name} ({self.organisation})" if self.organisation else self.name


class Indicator(models.Model):
    """One row of Form 03 under an Aspect (75 in total). Loaded by load_instruments."""
    aspect = models.ForeignKey(Aspect, on_delete=models.CASCADE, related_name="indicators")
    order = models.PositiveSmallIntegerField()
    numeral = models.CharField(max_length=8)
    text = models.TextField()

    class Meta:
        ordering = ["aspect__number", "order"]
        unique_together = ("aspect", "order")

    def __str__(self):
        return f"{self.aspect.number}.{self.numeral} {self.text[:60]}"


class AspectGrade(models.Model):
    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name="grades")
    aspect = models.ForeignKey(Aspect, on_delete=models.PROTECT)
    grade = models.PositiveSmallIntegerField("Summary judgement", choices=GRADE_CHOICES, null=True, blank=True)
    evidence = models.TextField(blank=True)
    # Form 03: the three boxes at the end of each Aspect
    strengths = models.TextField(blank=True)
    areas_for_improvement = models.TextField(blank=True)
    follow_up_actions = models.TextField(blank=True)

    class Meta:
        unique_together = ("evaluation", "aspect")
        ordering = ["aspect__number"]

    @property
    def grade_name(self):
        return GRADE_NAMES.get(self.grade, "")

    @property
    def suggested_grade(self):
        """ENCAPSULATION: the Aspect grade works out its own suggestion (Form 03 calls the grade a
        'summary judgement', so the evaluator can confirm or change it)."""
        return average_to_grade(IndicatorRating.objects.filter(
            evaluation=self.evaluation, indicator__aspect=self.aspect).values_list("rating", flat=True))

    @property
    def suggested_name(self):
        return grade_name(self.suggested_grade)


class IndicatorRating(RatedRow):
    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name="indicator_ratings")
    indicator = models.ForeignKey(Indicator, on_delete=models.PROTECT)

    class Meta:
        unique_together = ("evaluation", "indicator")
        ordering = ["indicator__aspect__number", "indicator__order"]


# ---------------------------------------------------------------- Form 01: Lesson observation
class LessonIndicator(models.Model):
    """One of the 35 indicators of Form 01."""
    content_area = models.CharField(max_length=60)
    number = models.PositiveSmallIntegerField(unique=True)
    text = models.TextField()

    class Meta:
        ordering = ["number"]

    def __str__(self):
        return f"{self.number}. {self.text[:60]}"


class LessonObservation(models.Model):
    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name="lesson_observations")
    observation_no = models.PositiveSmallIntegerField(default=1)
    teacher_name = models.CharField(max_length=150)
    qualification = models.CharField(max_length=60, blank=True)
    gender = models.CharField(max_length=1, choices=[("M", "Male"), ("F", "Female")], blank=True)
    experience_years = models.PositiveSmallIntegerField("Experience (years)", null=True, blank=True)
    class_name = models.CharField("Class", max_length=40)
    subject = models.CharField(max_length=80)
    topic = models.CharField(max_length=200, blank=True)
    time_started = models.TimeField(null=True, blank=True)
    time_stopped = models.TimeField(null=True, blank=True)
    summary = models.TextField("Summary of observation", blank=True)
    strengths = models.TextField("Strengths of the teacher", blank=True)
    areas_for_improvement = models.TextField(blank=True)
    follow_up_actions = models.TextField(blank=True)
    evaluator_id = models.CharField("Evaluator's ID", max_length=40, blank=True)
    evaluator_gsm = models.CharField("Evaluator's GSM no.", max_length=30, blank=True)
    observed_on = models.DateField(default=date.today)

    class Meta:
        ordering = ["evaluation", "observation_no"]

    def __str__(self):
        return f"Lesson {self.observation_no}: {self.teacher_name} ({self.subject})"

    @property
    def average_rating(self):
        """ENCAPSULATION: a lesson observation calculates its own average and grade."""
        return average(r.rating for r in self.ratings.all())

    @property
    def overall_grade(self):
        return average_to_grade(r.rating for r in self.ratings.all())

    @property
    def overall_name(self):
        return grade_name(self.overall_grade)


class LessonRating(RatedRow):
    observation = models.ForeignKey(LessonObservation, on_delete=models.CASCADE, related_name="ratings")
    indicator = models.ForeignKey(LessonIndicator, on_delete=models.PROTECT)

    class Meta:
        unique_together = ("observation", "indicator")
        ordering = ["indicator__number"]


# ---------------------------------------------------------------- Form 02: School records
class RecordItem(models.Model):
    STATUTORY, NON_STATUTORY = "statutory", "non_statutory"
    category = models.CharField(max_length=15, choices=[(STATUTORY, "Statutory"), (NON_STATUTORY, "Non-statutory")])
    number = models.PositiveSmallIntegerField()
    name = models.CharField(max_length=200)

    class Meta:
        ordering = ["category", "number"]
        unique_together = ("category", "number")

    def __str__(self):
        return self.name


class RecordCheck(models.Model):
    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name="record_checks")
    item = models.ForeignKey(RecordItem, on_delete=models.PROTECT)
    available = models.BooleanField(null=True, blank=True, help_text="Yes = available, No = not available")
    up_to_date = models.BooleanField(null=True, blank=True, help_text="Yes = up to date, No = not updated")
    remark = models.CharField(max_length=250, blank=True)

    class Meta:
        unique_together = ("evaluation", "item")
        ordering = ["item__category", "item__number"]


# ---------------------------------------------------------------- Form 04 and Form 05: enrolment and staff
class EnrolmentRecord(HeadcountRecord):
    """Enrolment and attendance of one class, for a WSE (Form 04) or a follow-through (Form 05).
    INHERITANCE: counts and totals come from HeadcountRecord."""
    evaluation = models.ForeignKey(Evaluation, null=True, blank=True, on_delete=models.CASCADE, related_name="enrolment")
    follow_through = models.ForeignKey("FollowThrough", null=True, blank=True, on_delete=models.CASCADE,
                                       related_name="enrolment")
    class_name = models.CharField(max_length=30)

    @property
    def label(self):
        return self.class_name


class StaffRecord(HeadcountRecord):
    """Personnel by category (Form 04 C to E, Form 05). Counts and totals come from HeadcountRecord."""
    evaluation = models.ForeignKey(Evaluation, null=True, blank=True, on_delete=models.CASCADE, related_name="staff")
    follow_through = models.ForeignKey("FollowThrough", null=True, blank=True, on_delete=models.CASCADE,
                                       related_name="staff")
    category = models.CharField(max_length=60)

    @property
    def label(self):
        return self.category

    @property
    def is_permanent_teacher(self):
        return self.category.lower().startswith("permanent")


class Recommendation(models.Model):
    OPEN, IN_PROGRESS, RESOLVED, VERIFIED = "open", "in_progress", "resolved", "verified"
    STATUS_CHOICES = [(OPEN, "Open"), (IN_PROGRESS, "In progress"), (RESOLVED, "Resolved (awaiting check)"),
                      (VERIFIED, "Verified and closed")]
    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name="recommendations")
    aspect = models.ForeignKey(Aspect, null=True, blank=True, on_delete=models.SET_NULL)
    action_required = models.TextField()
    owner = models.CharField("Action owner", max_length=150)
    due_date = models.DateField()
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=OPEN)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["due_date"]

    def __str__(self):
        return f"Recommendation {self.pk} ({self.evaluation.school})"

    @property
    def is_overdue(self):
        """Overdue is calculated from the due date; it is not stored (FR8)."""
        return self.status in (self.OPEN, self.IN_PROGRESS) and self.due_date < timezone.localdate()

    @property
    def display_status(self):
        return "Overdue" if self.is_overdue else self.get_status_display()


class StatusUpdate(models.Model):
    recommendation = models.ForeignKey(Recommendation, on_delete=models.CASCADE, related_name="updates")
    old_status = models.CharField(max_length=12)
    new_status = models.CharField(max_length=12)
    note = models.TextField(blank=True)
    evidence_file = models.FileField(upload_to="evidence/", blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    updated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-updated_at"]


class FollowThrough(models.Model):
    """Form 05. `evaluation` is the PREVIOUS evaluation being followed up; its recommendations
    become the 'observations from the previous evaluation'."""
    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name="follow_throughs")
    planned_date = models.DateField()
    present_date = models.DateField("Date of present evaluation", null=True, blank=True)
    completed = models.BooleanField(default=False)
    outcome_note = models.TextField(blank=True)
    lead_evaluator = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="led_follow_throughs")
    lead_comments = models.TextField("Comments by the lead evaluator", blank=True)
    closed_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["planned_date"]

    @property
    def status(self):
        if self.completed:
            return "Closed"
        return "In progress" if self.present_date else "Planned"

    @property
    def teacher_learner_ratio(self):
        """Learners enrolled divided by permanent teaching staff (Form 05)."""
        learners = sum(r.enrolled_total for r in self.enrolment.all())
        teachers = sum(s.enrolled_total for s in self.staff.all() if s.is_permanent_teacher)
        return f"1 : {round(learners / teachers)}" if teachers and learners else ""


class FollowThroughItem(models.Model):
    """One observation (a recommendation from the previous evaluation) and the action taken on it."""
    follow_through = models.ForeignKey(FollowThrough, on_delete=models.CASCADE, related_name="items")
    recommendation = models.ForeignKey(Recommendation, on_delete=models.CASCADE, related_name="follow_through_items")
    action_taken = models.TextField(blank=True)
    status_at_visit = models.CharField(max_length=12, choices=Recommendation.STATUS_CHOICES, blank=True)

    class Meta:
        unique_together = ("follow_through", "recommendation")
        ordering = ["recommendation__due_date", "id"]


class AuditLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=200)
    detail = models.CharField(max_length=300, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-timestamp"]


def log(user, action, detail=""):
    AuditLog.objects.create(user=user, action=action, detail=detail[:300])
