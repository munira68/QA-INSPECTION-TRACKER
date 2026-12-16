"""Friendly failure pages. A person should never meet a bare technical message.

Each page says in plain words what happened, that the work is not lost where that is true,
and offers a button to try again. Background (fetch) requests get a JSON answer instead of a page.
"""
from django.http import JsonResponse
from django.shortcuts import render


def csrf_failure(request, reason=""):
    """The page was open so long that its safety token expired, or the person signed out in another tab."""
    if request.headers.get("X-Requested-With") == "fetch":
        resp = JsonResponse({"ok": False, "message": "Your sign-in has expired for safety."}, status=403)
        resp["X-QA-Reason"] = "session"
        return resp
    return render(request, "tracker/error_page.html", {
        "code": "Session expired", "title": "This page was open for too long",
        "text": "For your safety the page has expired. Nothing was deleted. Go back, reload the page and try again. "
                "Anything you typed on a form is kept on this device and will be offered back to you.",
        "retry": True}, status=403)
