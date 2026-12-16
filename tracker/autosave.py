"""Background saving: the answers sent to the browser script when a form is saved without leaving the page.

MODULARIZATION: every screen answers the autosave script in the same way, through these few functions,
so the JSON shape is written once. REUSABILITY: five forms use the same helpers.

The script (static/tracker/autosave.js) posts the whole form with autosave=1. The server saves exactly as it
does for the Save button, but returns JSON and never submits, closes or redirects.
"""
from django.http import JsonResponse
from django.utils import timezone

from .models import log


def is_autosave(request):
    return request.method == "POST" and request.POST.get("autosave") == "1"


def is_background(request):
    """True for the automatic 30-second save (not the Save button)."""
    return is_autosave(request) and request.POST.get("manual") != "1"


def saved(request, action="", target="", warnings=()):
    """The work was kept. The audit log records only a deliberate Save press, not every 30-second autosave."""
    if action and request.POST.get("manual") == "1":
        log(request.user, action, target)
    return JsonResponse({"ok": True, "saved_at": timezone.localtime().strftime("%H:%M:%S"), "warnings": list(warnings)})


def invalid(form=None, message="", problems=()):
    """Nothing was saved because a value is not acceptable; say which field in plain words."""
    problems = list(problems)
    if form is not None:
        for name, errs in form.errors.items():
            label = form.fields[name].label or name if name in form.fields else "Form"
            problems.append(f"{label}: {' '.join(errs)}")
    return JsonResponse({"ok": False, "message": message or "Some values are not acceptable.", "problems": problems},
                        status=400)
