"""The grading scale of the Handbook (FME, 2016), kept in ONE module.

REUSABILITY (DRY): the scale, its names and the 'average to grade' rule are written once here and are
used by indicator ratings, lesson observations, Aspect grades, the PDF report and the dashboard.
MODULARIZATION: grading rules are separated from the database models and from the screens.
"""

GRADE_CHOICES = [(1, "1 - Outstanding"), (2, "2 - Good"), (3, "3 - Fair"), (4, "4 - Poor"), (5, "5 - Very poor")]
GRADE_NAMES = {1: "Outstanding", 2: "Good", 3: "Fair", 4: "Poor", 5: "Very poor"}

# Schools graded Fair, Poor or Very poor receive a follow-through evaluation (FME, 2016).
FOLLOW_THROUGH_FROM_GRADE = 3


def grade_name(grade):
    """Name of a grade, or an empty string when it is not graded."""
    return GRADE_NAMES.get(grade, "")


def average_to_grade(ratings):
    """Average a list of 1-5 ratings and round it to the nearest whole grade (None when empty).
    Used wherever the system SUGGESTS a grade; the evaluator always makes the final judgement."""
    values = [r for r in ratings if r]
    if not values:
        return None
    return int(round(sum(values) / len(values) + 1e-9))


def average(ratings, places=1):
    values = [r for r in ratings if r]
    return round(sum(values) / len(values), places) if values else None
