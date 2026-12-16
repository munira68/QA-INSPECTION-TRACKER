"""PDF reports: the combined WSE report (Forms 01 to 04) and the follow-through report (Form 05).

DESIGN
    A report is a list of SECTIONS. Every section is a class that inherits ReportSection and answers the same
    question, body(): "what do you add to the page?". The report does not care which kind of section it holds.
    - POLYMORPHISM:  AspectsSection, LessonsSection, RecordsSection... each implement body() in their own way.
    - INHERITANCE:   all sections inherit title handling and the empty-section rule from ReportSection
                     (the TEMPLATE METHOD pattern: build() is fixed, body() is filled in by each subclass).
    - REUSABILITY:   make_table() and esc() are written once; headcount_tables() draws both the WSE and the
                     follow-through enrolment tables.
    - MODULARIZATION: report drawing lives here, away from the views and the database models.
"""
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import services
from .grading import grade_name
from .models import RecordItem

NAVY = colors.HexColor("#1F3864")
FULL_WIDTH = 17 * cm


# ---------------------------------------------------------------- shared helpers (REUSABILITY)
def esc(text):
    """Make user-typed text safe for the PDF engine: '<' and '&' would otherwise break the report."""
    return escape(str(text if text not in (None, "") else "-")).replace("\n", "<br/>")


def yes_no(value):
    return {True: "Yes", False: "No"}.get(value, "-")


def grade_text(grade):
    return f"{grade} - {grade_name(grade)}" if grade else "-"


def make_styles():
    ss = getSampleStyleSheet()
    ss.add(ParagraphStyle("Small", parent=ss["BodyText"], fontSize=8.5, leading=10.5))
    ss.add(ParagraphStyle("SmallBold", parent=ss["Small"], fontName="Helvetica-Bold"))
    return ss


def make_table(rows, widths, styles, header=True, label_column=False):
    """One table look for the whole report. Cells given as plain text are wrapped so long text never overflows."""
    cells = [[c if not isinstance(c, (str, int, float)) else Paragraph(esc(c), styles["Small"]) for c in row]
             for row in rows]
    table = Table(cells, colWidths=widths, repeatRows=1 if header else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("FONTSIZE", (0, 0), (-1, -1), 8.5), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), NAVY)]
        cells[0] = [Paragraph(f'<font color="white"><b>{esc(c)}</b></font>', styles["Small"]) if isinstance(c, str) else c
                    for c in rows[0]]
        table = Table(cells, colWidths=widths, repeatRows=1)
    if label_column:
        style += [("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke)]
    table.setStyle(TableStyle(style))
    return table


def text_block(styles, heading, text):
    return [Paragraph(f"<b>{esc(heading)}</b>", styles["Small"]), Paragraph(esc(text), styles["BodyText"])]


def headcount_tables(styles, groups):
    """Enrolment or staff tables for any headcount groups (shared by Form 04 and Form 05)."""
    out = []
    for g in groups:
        rows = [[g["title"], "Enrolled M", "F", "Total", "Attended M", "F", "Total"]]
        for r in g["rows"]:
            rows.append([r["label"], r["em"] if r["em"] is not None else "-", r["ef"] if r["ef"] is not None else "-",
                         r["et"], r["am"] if r["am"] is not None else "-", r["af"] if r["af"] is not None else "-", r["at"]])
        rows.append(["Total"] + g["totals"])
        out += [make_table(rows, [4.4 * cm] + [2.1 * cm] * 6, styles), Spacer(1, 6)]
    return out


# ---------------------------------------------------------------- sections (POLYMORPHISM)
class ReportSection:
    """Base class. Subclasses implement body() and return the list of things to draw."""
    title = ""

    def __init__(self, styles):
        self.styles = styles

    def body(self):
        raise NotImplementedError

    def build(self):
        """TEMPLATE METHOD: a section with nothing to show is left out; otherwise it gets its heading."""
        content = self.body()
        if not content:
            return []
        return [Paragraph(self.title, self.styles["Heading2"]), *content, Spacer(1, 8)]


class EvaluationSection(ReportSection):
    def __init__(self, styles, evaluation):
        super().__init__(styles)
        self.ev = evaluation


class SchoolProfileSection(EvaluationSection):
    title = "1. School profile and visit"

    def body(self):
        ev, sc, st = self.ev, self.ev.school, self.styles
        team = ", ".join(u.get_full_name() or u.username for u in ev.team.all()) or "-"
        pairs = [
            ("School", sc.name), ("School code / LGEA code", f"{sc.school_code or '-'} / {sc.lgea_code or '-'}"),
            ("Local government area", sc.lga), ("Ownership", sc.get_school_type_display()),
            ("Level", sc.get_level_display() or "-"),
            ("Operational mode", " / ".join(x for x in (sc.get_operational_mode_display(), sc.get_shift_display()) if x) or "-"),
            ("Co-educational or single-sex", sc.get_sex_type_display() or "-"), ("Location", sc.get_location_display() or "-"),
            ("Address", ", ".join(x for x in (sc.address, sc.town_village) if x) or "-"),
            ("Head of school", f"{sc.head_name or '-'} {sc.head_phone}".strip()),
            ("Date of visit", ev.visit_date.strftime("%d %B %Y")), ("Term or session", ev.term_session or "-"),
            ("Phase/age of learners", ev.phase_age or "-"),
            ("Learners (boys / girls / total)", f"{ev.num_boys if ev.num_boys is not None else '-'} / "
                                                f"{ev.num_girls if ev.num_girls is not None else '-'} / {ev.total_learners if ev.total_learners is not None else '-'}"),
            ("Asst. HT/VPs and HODs", f"{ev.num_asst_heads if ev.num_asst_heads is not None else '-'} and {('6 or more' if ev.num_hods >= 6 else ev.num_hods) if ev.num_hods is not None else '-'}"),
            ("Guidance counsellors (M / F)", f"{ev.counsellors_m if ev.counsellors_m is not None else '-'} / {ev.counsellors_f if ev.counsellors_f is not None else '-'}"),
            ("Source of funds", ev.funding_sources or "-"), ("Lessons observed", ev.lessons_observed),
            ("Lead evaluator", ev.lead_evaluator.get_full_name() or ev.lead_evaluator.username), ("Team", team),
        ]
        out = [make_table(pairs, [5.5 * cm, 11.5 * cm], st, header=False, label_column=True), Spacer(1, 6)]
        for heading, value in (("Description of the school", ev.school_description), ("What the school does well", ev.does_well),
                               ("What the school should do to improve", ev.should_improve)):
            if value:
                out += text_block(st, heading, value)
        return out


class AspectsSection(EvaluationSection):
    title = "2. Judgements by Aspect (Form 03)"

    def body(self):
        st, ev = self.styles, self.ev
        blocks = services.aspect_blocks(ev)
        rows = [["No.", "Aspect", "Summary judgement"]]
        for b in blocks:
            rows.append([f"1.{b['grade'].aspect.number}", b["grade"].aspect.name, grade_text(b["grade"].grade)])
        rows.append(["1.8", "Overall effectiveness of the school", grade_text(ev.overall_grade)])
        out = [make_table(rows, [1.5 * cm, 11 * cm, 4.5 * cm], st), Spacer(1, 6)]
        if ev.summary:
            out += text_block(st, "Summary of main findings", ev.summary) + [Spacer(1, 6)]
        for b in blocks:
            g = b["grade"]
            out.append(Paragraph(f"1.{g.aspect.number} {esc(g.aspect.name)}: {esc(grade_text(g.grade))}", st["Heading3"]))
            rows = [["S/N", "Indicator", "Rating"]] + [[r["numeral"], r["text"], grade_text(r["value"])] for r in b["rows"]]
            out.append(make_table(rows, [1.2 * cm, 12.3 * cm, 3.5 * cm], st))
            out.append(Spacer(1, 4))
            out.append(make_table([["Strengths", "Areas for improvement", "Follow-up actions"],
                                   [g.strengths or "-", g.areas_for_improvement or "-", g.follow_up_actions or "-"]],
                                  [5.67 * cm] * 3, st))
            out.append(Spacer(1, 8))
        return out


class LessonsSection(EvaluationSection):
    title = "3. Lesson observations (Form 01)"

    def body(self):
        lessons = list(self.ev.lesson_observations.prefetch_related("ratings"))
        if not lessons:
            return []
        st = self.styles
        rows = [["No.", "Teacher", "Class", "Subject", "Topic", "Result"]]
        for les in lessons:
            rows.append([les.observation_no, les.teacher_name, les.class_name, les.subject, les.topic or "-",
                         f"{grade_text(les.overall_grade)} (avg {les.average_rating})" if les.overall_grade else "not rated"])
        out = [make_table(rows, [1 * cm, 3.8 * cm, 2 * cm, 3.4 * cm, 3.6 * cm, 3.2 * cm], st), Spacer(1, 6)]
        for les in lessons:
            if les.summary or les.strengths or les.areas_for_improvement or les.follow_up_actions:
                out.append(Paragraph(f"<b>Lesson {les.observation_no}: {esc(les.teacher_name)}</b>", st["Small"]))
                out.append(make_table([["Summary", "Strengths", "Areas for improvement", "Follow-up actions"],
                                       [les.summary or "-", les.strengths or "-", les.areas_for_improvement or "-",
                                        les.follow_up_actions or "-"]], [4.25 * cm] * 4, st))
                out.append(Spacer(1, 6))
        out.append(Paragraph("The 35 indicator ratings of each lesson are kept in the system.", st["Small"]))
        return out


class RecordsSection(EvaluationSection):
    title = "4. School records (Form 02)"

    def body(self):
        if not self.ev.record_checks.exists():
            return []
        st, out = self.styles, []
        for sec in services.record_sections(self.ev):
            rows = [[sec["title"], "Record", "Available", "Up to date", "Remark"]]
            rows += [[c.item.number, c.item.name, yes_no(c.available), yes_no(c.up_to_date), c.remark or "-"] for c in sec["rows"]]
            out += [make_table(rows, [2.4 * cm, 5.6 * cm, 1.8 * cm, 1.9 * cm, 5.3 * cm], st), Spacer(1, 6)]
        if self.ev.records_observation:
            out += text_block(st, "Observation", self.ev.records_observation)
        if self.ev.records_recommendation:
            out += text_block(st, "Recommendation", self.ev.records_recommendation)
        return out


class EnrolmentSection(EvaluationSection):
    title = "5. Enrolment, attendance and staff (Form 04)"

    def body(self):
        ev, st = self.ev, self.styles
        if not ev.classes_filled and not ev.staff.filter(enrolled_male__isnull=False).exists():
            return []
        out = [Paragraph("<b>A. Learners</b>", st["Small"])] + headcount_tables(st, services.headcount_groups(ev.enrolment.all()))
        out += [Paragraph("<b>B. Staff</b>", st["Small"])] + headcount_tables(st, services.headcount_groups(ev.staff.all()))
        if ev.enrolment_comments:
            out += text_block(st, "Observation / comments", ev.enrolment_comments)
        if ev.enrolment_recommendation:
            out += text_block(st, "Recommendation", ev.enrolment_recommendation)
        return out


class RecommendationsSection(EvaluationSection):
    title = "6. Recommendations"

    def body(self):
        recs = list(self.ev.recommendations.select_related("aspect"))
        st = self.styles
        if not recs:
            return [Paragraph("No recommendations recorded.", st["BodyText"])]
        rows = [["Aspect", "Action required", "Owner", "Due date", "Status"]]
        rows += [[r.aspect.name, r.action_required, r.owner, r.due_date.strftime("%d %b %Y"), r.display_status] for r in recs]
        out = [make_table(rows, [3 * cm, 6.2 * cm, 3 * cm, 2.3 * cm, 2.5 * cm], st)]
        if self.ev.needs_follow_through():
            out += [Spacer(1, 6), Paragraph("This school is graded fair, poor or very poor and will receive a follow-through "
                                            "evaluation six to twelve months after this report.", st["Small"])]
        return out


class SignaturesSection(EvaluationSection):
    title = "7. Evaluators"

    def body(self):
        st, ev = self.styles, self.ev
        rows = [["Name", "Organisation", "Signature"]]
        rows.append([ev.lead_evaluator.get_full_name() or ev.lead_evaluator.username, "EQAA (lead evaluator)", ""])
        rows += [[u.get_full_name() or u.username, "EQAA", ""] for u in ev.team.all()]
        rows += [[x.name, x.organisation or "-", ""] for x in ev.external_evaluators.all()]
        return [make_table(rows, [6 * cm, 6 * cm, 5 * cm], st), Spacer(1, 6),
                Paragraph(f"Report status: {esc(ev.get_status_display())}", st["Small"])]


# ---- Form 05 sections
class FollowThroughSection(ReportSection):
    def __init__(self, styles, follow_through):
        super().__init__(styles)
        self.ft = follow_through


class FollowThroughHeaderSection(FollowThroughSection):
    title = "1. School and dates"

    def body(self):
        ft, ev = self.ft, self.ft.evaluation
        pairs = [("School", ev.school.name), ("School code", ev.school.school_code or "-"), ("Local government area", ev.school.lga),
                 ("Head of school", f"{ev.school.head_name or '-'} {ev.school.head_phone}".strip()),
                 ("Date of previous evaluation", ev.visit_date.strftime("%d %B %Y")),
                 ("Previous overall grade", grade_text(ev.overall_grade)),
                 ("Date of present evaluation", ft.present_date.strftime("%d %B %Y") if ft.present_date else "-"),
                 ("Status", ft.status)]
        return [make_table(pairs, [5.5 * cm, 11.5 * cm], self.styles, header=False, label_column=True)]


class FollowThroughObservationsSection(FollowThroughSection):
    title = "2. Observations from the previous evaluation and action taken"

    def body(self):
        items = list(self.ft.items.select_related("recommendation__aspect"))
        if not items:
            return [Paragraph("The previous evaluation had no recommendations to follow up.", self.styles["BodyText"])]
        rows = [["No.", "Observation (recommendation)", "Action taken by the school", "Status found"]]
        for n, it in enumerate(items, 1):
            rows.append([n, f"{it.recommendation.aspect.name}: {it.recommendation.action_required}",
                         it.action_taken or "-", it.get_status_at_visit_display() or "-"])
        return [make_table(rows, [1 * cm, 7 * cm, 6.5 * cm, 2.5 * cm], self.styles)]


class FollowThroughHeadcountSection(FollowThroughSection):
    title = "3. Enrolment, attendance and staff"

    def body(self):
        st = self.styles
        out = [Paragraph("<b>Learners</b>", st["Small"])] + headcount_tables(st, services.headcount_groups(self.ft.enrolment.all()))
        out += [Paragraph("<b>Staff</b>", st["Small"])] + headcount_tables(st, services.headcount_groups(self.ft.staff.all()))
        out.append(Paragraph(f"<b>Teacher/learner ratio:</b> {esc(self.ft.teacher_learner_ratio or 'not available')}", st["Small"]))
        return out


class FollowThroughClosingSection(FollowThroughSection):
    title = "4. Comments by the lead evaluator"

    def body(self):
        ft, st = self.ft, self.styles
        lead = ft.lead_evaluator.get_full_name() or ft.lead_evaluator.username if ft.lead_evaluator else "-"
        return text_block(st, "Comments", ft.lead_comments) + [Spacer(1, 18), make_table(
            [["Lead evaluator", "Signature", "Date"], [lead, "", ft.closed_on.strftime("%d %B %Y") if ft.closed_on else ""]],
            [6 * cm, 6 * cm, 5 * cm], st)]


# ---------------------------------------------------------------- the report itself
class Report:
    """Puts a list of sections on A4 pages with a page number in the footer."""

    def __init__(self, title, subtitle, sections, styles):
        self.title, self.subtitle, self.sections, self.styles = title, subtitle, sections, styles

    @staticmethod
    def _footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.drawString(2 * cm, 1.2 * cm, "Zamfara State Education Quality Assurance Authority")
        canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {doc.page}")
        canvas.restoreState()

    def build_pdf(self):
        buf = BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                                bottomMargin=2 * cm, title=self.title)
        story = [Paragraph("Zamfara State Education Quality Assurance Authority", self.styles["Title"]),
                 Paragraph(esc(self.subtitle), self.styles["Heading2"]), Spacer(1, 6)]
        for section in self.sections:
            story += section.build()                      # POLYMORPHISM: every section builds itself
        doc.build(story, onFirstPage=self._footer, onLaterPages=self._footer)
        return buf.getvalue()


def build_report(evaluation):
    """The combined Whole School Evaluation report: Forms 03, 01, 02 and 04, recommendations and signatures."""
    st = make_styles()
    sections = [cls(st, evaluation) for cls in (SchoolProfileSection, AspectsSection, LessonsSection, RecordsSection,
                                                EnrolmentSection, RecommendationsSection, SignaturesSection)]
    return Report("Whole School Evaluation Report", f"Whole School Evaluation Report: {evaluation.school.name}",
                  sections, st).build_pdf()


def build_follow_through_report(follow_through):
    """The follow-through report (Form 05)."""
    st = make_styles()
    sections = [cls(st, follow_through) for cls in (FollowThroughHeaderSection, FollowThroughObservationsSection,
                                                    FollowThroughHeadcountSection, FollowThroughClosingSection)]
    return Report("Follow-Through Evaluation Report", f"Follow-Through Evaluation Report: {follow_through.evaluation.school.name}",
                  sections, st).build_pdf()
