"""A person holding a temporary password may only change it (or sign out) until they have chosen their own."""
from django.shortcuts import redirect
from django.urls import reverse


class ForcePasswordChange:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        profile = getattr(user, "profile", None) if user.is_authenticated else None
        if profile and profile.must_change_password:
            allowed = (reverse("password_change"), reverse("logout"))
            if request.path not in allowed and not request.path.startswith("/static/"):
                return redirect("password_change")
        return self.get_response(request)
