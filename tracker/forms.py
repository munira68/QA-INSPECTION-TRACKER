from datetime import date

from django import forms
from django.core.validators import MaxValueValidator, MinValueValidator
from django.contrib.auth import get_user_model

from .models import Evaluation, FollowThrough, LessonObservation, Profile, Recommendation, School

User = get_user_model()


# ---------------------------------------------------------------- reusable base classes
class StyledFormMixin:
    """REUSABILITY + INHERITANCE: every form in the system gets the same Bootstrap styling by inheriting
    this one class, instead of repeating the styling code in each form."""

    def _apply_style(self):
        for f in self.fields.values():
            css = "form-select" if isinstance(f.widget, forms.Select) else "form-control"
            if isinstance(f.widget, forms.CheckboxInput):
                css = "form-check-input"
            f.widget.attrs.setdefault("class", css)


class StyledModelForm(StyledFormMixin, forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_style()


class StyledForm(StyledFormMixin, forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_style()


def limit(field, low, high):
    """One place to say 'this number must be a whole number from low to high': the browser box and the server agree."""
    field.validators += [MinValueValidator(low), MaxValueValidator(high)]
    field.widget.attrs.update({"min": low, "max": high, "step": 1, "inputmode": "numeric"})


HOD_CHOICES = [("", "-")] + [(str(n), str(n)) for n in range(6)] + [("6", "6 or more")]
DATE_INPUT = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


# ---------------------------------------------------------------- forms
class SchoolForm(StyledModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        limit(self.fields["year_established"], 1900, date.today().year)

    class Meta:
        model = School
        fields = ["name", "school_code", "lgea_code", "lga", "school_type", "private_owner", "level", "sex_type",
                  "operational_mode", "shift", "location", "year_established", "address", "town_village", "phone",
                  "email", "head_name", "head_phone", "latitude", "longitude"]


class EvaluationCreateForm(StyledModelForm):
    team = forms.ModelMultipleChoiceField(queryset=User.objects.none(), required=False,
                                          help_text="Other evaluators on the team (hold Ctrl to select several)")

    class Meta:
        model = Evaluation
        fields = ["school", "visit_date", "team"]
        widgets = {"visit_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["team"].queryset = User.objects.filter(
            profile__role__in=[Profile.LEAD, Profile.EVALUATOR]).order_by("first_name", "username")


class EvaluationDetailsForm(StyledModelForm):
    """Form 03 header and profile figures, the overall effectiveness grade (1.8) and the summary."""

    class Meta:
        model = Evaluation
        fields = ["term_session", "phase_age", "num_boys", "num_girls", "num_asst_heads", "num_hods",
                  "teachers_in_compound_m", "teachers_in_compound_f", "counsellors_m", "counsellors_f",
                  "funding_sources", "school_description", "does_well", "should_improve",
                  "overall_grade", "summary"]
        widgets = {"school_description": forms.Textarea(attrs={"rows": 3}),
                   "does_well": forms.Textarea(attrs={"rows": 3}),
                   "should_improve": forms.Textarea(attrs={"rows": 3}),
                   "summary": forms.Textarea(attrs={"rows": 5})}

    num_hods = forms.TypedChoiceField(label="No. of HODs", choices=HOD_CHOICES, coerce=int, empty_value=None,
                                      required=False, help_text='Choose "6 or more" when there are six or more.')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("num_boys", "num_girls"):
            limit(self.fields[name], 0, 20000)
        for name in ("num_asst_heads", "teachers_in_compound_m", "teachers_in_compound_f",
                     "counsellors_m", "counsellors_f"):
            limit(self.fields[name], 0, 500)
        if self.instance and (self.instance.num_hods or 0) > 6:    # old figures above 6 show as "6 or more"
            self.initial["num_hods"] = 6

    # ENCAPSULATION: the form knows which of its fields belong to the numbers block and which to the text block,
    # so the template does not have to.
    NUMBER_FIELDS = ["term_session", "phase_age", "num_boys", "num_girls", "num_asst_heads", "num_hods",
                     "teachers_in_compound_m", "teachers_in_compound_f", "counsellors_m", "counsellors_f",
                     "funding_sources"]
    TEXT_FIELDS = ["school_description", "does_well", "should_improve"]

    def number_fields(self):
        return [self[n] for n in self.NUMBER_FIELDS]

    def text_fields(self):
        return [self[n] for n in self.TEXT_FIELDS]


class LessonObservationForm(StyledModelForm):
    """Form 01 background block and closing comments (the 35 ratings are posted by the rating table)."""

    class Meta:
        model = LessonObservation
        fields = ["teacher_name", "qualification", "gender", "experience_years", "class_name", "subject", "topic",
                  "time_started", "time_stopped", "observed_on", "summary", "strengths", "areas_for_improvement",
                  "follow_up_actions", "evaluator_id", "evaluator_gsm"]
        widgets = {"time_started": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
                   "time_stopped": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
                   "observed_on": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "summary": forms.Textarea(attrs={"rows": 3}), "strengths": forms.Textarea(attrs={"rows": 3}),
                   "areas_for_improvement": forms.Textarea(attrs={"rows": 3}),
                   "follow_up_actions": forms.Textarea(attrs={"rows": 3})}

    BACKGROUND = ["teacher_name", "qualification", "gender", "experience_years", "class_name", "subject", "topic",
                  "time_started", "time_stopped", "observed_on"]
    CLOSING = ["summary", "strengths", "areas_for_improvement", "follow_up_actions"]
    EVALUATOR = ["evaluator_id", "evaluator_gsm"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        limit(self.fields["experience_years"], 0, 60)

    def background_fields(self):
        return [self[n] for n in self.BACKGROUND]

    def closing_fields(self):
        return [self[n] for n in self.CLOSING]

    def evaluator_fields(self):
        return [self[n] for n in self.EVALUATOR]

    def clean(self):
        data = super().clean()
        start, stop = data.get("time_started"), data.get("time_stopped")
        if start and stop and stop <= start:
            self.add_error("time_stopped", "The time stopped must be after the time started.")
        return data


class RecommendationForm(StyledModelForm):
    class Meta:
        model = Recommendation
        fields = ["aspect", "action_required", "owner", "due_date"]
        widgets = {"action_required": forms.Textarea(attrs={"rows": 3}),
                   "due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def clean_due_date(self):
        d = self.cleaned_data["due_date"]
        if d < date.today():
            raise forms.ValidationError("The due date cannot be in the past.")
        return d


class StatusUpdateForm(StyledForm):
    new_status = forms.ChoiceField()
    note = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), required=False)
    evidence_file = forms.FileField(required=False)

    def __init__(self, *a, choices=None, **k):
        super().__init__(*a, **k)
        self.fields["new_status"].choices = choices or []

    def clean(self):
        data = super().clean()
        if data.get("new_status") == Recommendation.RESOLVED and not (data.get("note") or data.get("evidence_file")):
            raise forms.ValidationError("Add a note or an evidence file when marking an action as resolved.")
        return data


class FollowThroughForm(StyledModelForm):
    class Meta:
        model = FollowThrough
        fields = ["planned_date"]
        widgets = {"planned_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}


class FollowThroughVisitForm(StyledModelForm):
    """Form 05 header (date of the present evaluation) and the lead evaluator's comments."""

    class Meta:
        model = FollowThrough
        fields = ["present_date", "lead_comments"]
        widgets = {"present_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "lead_comments": forms.Textarea(attrs={"rows": 5})}
