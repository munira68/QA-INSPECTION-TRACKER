"""Lets templates ask the same permission questions as the views (one set of rules, in permissions.py)."""
from django import template

from .. import permissions

register = template.Library()


@register.filter
def lead_forms_visible(evaluation, user):
    """True when this user may see Form 03 and Form 02 of the evaluation."""
    return permissions.can_view_lead_forms(user, evaluation)


@register.filter
def lead_forms_editable(evaluation, user):
    return permissions.can_edit_lead_forms(user, evaluation)
