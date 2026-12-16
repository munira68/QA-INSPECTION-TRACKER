"""Accounts: the 'sign in as' check, the lock-out after wrong passwords, and the user-management forms.
One place for everything about who may sign in, so views.py stays short (SEPARATION OF CONCERNS)."""
from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.core.cache import cache

from .forms import StyledForm, StyledFormMixin, StyledModelForm
from .models import Profile, School

User = get_user_model()

MAX_FAILURES = 5
LOCK_MINUTES = 15


class LoginThrottle:
    """Too many wrong passwords for one username -> that username is paused for a short time."""

    @staticmethod
    def _key(username):
        return "signin-fail:" + username.strip().lower()

    @classmethod
    def locked(cls, username):
        return cache.get(cls._key(username), 0) >= MAX_FAILURES

    @classmethod
    def failed(cls, username):
        key = cls._key(username)
        cache.set(key, cache.get(key, 0) + 1, LOCK_MINUTES * 60)

    @classmethod
    def clear(cls, username):
        cache.delete(cls._key(username))


class SignInForm(AuthenticationForm):
    """One sign-in page for everyone. The role comes from the account itself and is checked on every page."""

    def clean(self):
        username = self.cleaned_data.get("username", "")
        if username and LoginThrottle.locked(username):
            raise forms.ValidationError(
                f"Too many wrong attempts. For safety this account is paused for {LOCK_MINUTES} minutes. "
                "Wait, or ask the administrator to help.", code="locked")
        try:
            cleaned = super().clean()
        except forms.ValidationError:
            LoginThrottle.failed(username)
            raise
        LoginThrottle.clear(username)
        return cleaned


class _PasswordFieldsMixin:
    def clean_new_password(self, user=None):
        pw = self.cleaned_data["password1"]
        password_validation.validate_password(pw, user)
        return pw

    def clean(self):
        data = super().clean()
        if data.get("password1") and data.get("password2") and data["password1"] != data["password2"]:
            self.add_error("password2", "The two passwords are not the same.")
        return data


class UserCreateForm(_PasswordFieldsMixin, StyledForm):
    username = forms.CharField(max_length=150)
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    role = forms.ChoiceField(choices=Profile.ROLE_CHOICES)
    school = forms.ModelChoiceField(School.objects.all(), required=False, help_text="Only for a school head.")
    password1 = forms.CharField(label="Temporary password", widget=forms.PasswordInput(render_value=False))
    password2 = forms.CharField(label="Repeat password", widget=forms.PasswordInput(render_value=False))

    def clean_username(self):
        name = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=name).exists():
            raise forms.ValidationError("This username is already taken.")
        return name

    def clean_password1(self):
        return self.clean_new_password()

    def clean(self):
        data = super().clean()
        if data.get("role") == Profile.HEAD and not data.get("school"):
            self.add_error("school", "Choose the school this head belongs to.")
        return data

    def save(self):
        d = self.cleaned_data
        user = User.objects.create_user(d["username"], first_name=d["first_name"], last_name=d["last_name"],
                                        password=d["password1"])
        Profile.objects.update_or_create(user=user, defaults={
            "role": d["role"], "school": d["school"] if d["role"] == Profile.HEAD else None,
            "must_change_password": True})            # a temporary password: they choose their own at first sign-in
        return user


class UserEditForm(StyledForm):
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    role = forms.ChoiceField(choices=Profile.ROLE_CHOICES)
    school = forms.ModelChoiceField(School.objects.all(), required=False, help_text="Only for a school head.")
    is_active = forms.BooleanField(required=False, label="Account is active",
                                   help_text="Untick when someone leaves. Their past work is kept.")

    def __init__(self, *args, user=None, editing_self=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.user, self.editing_self = user, editing_self
        if editing_self:  # an administrator cannot lock themselves out by accident
            self.fields["role"].disabled = True
            self.fields["is_active"].disabled = True

    def clean(self):
        data = super().clean()
        if data.get("role") == Profile.HEAD and not data.get("school"):
            self.add_error("school", "Choose the school this head belongs to.")
        return data

    def save(self):
        d, u = self.cleaned_data, self.user
        u.first_name, u.last_name = d["first_name"], d["last_name"]
        if not self.editing_self:
            u.is_active = d["is_active"]
        u.save()
        if not self.editing_self:
            Profile.objects.update_or_create(user=u, defaults={
                "role": d["role"], "school": d["school"] if d["role"] == Profile.HEAD else None})
        return u


class AdminResetPasswordForm(_PasswordFieldsMixin, StyledForm):
    password1 = forms.CharField(label="New temporary password", widget=forms.PasswordInput(render_value=False))
    password2 = forms.CharField(label="Repeat password", widget=forms.PasswordInput(render_value=False))

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_password1(self):
        return self.clean_new_password(self.user)

    def save(self):
        self.user.set_password(self.cleaned_data["password1"])
        self.user.save()
        Profile.objects.filter(user=self.user).update(must_change_password=True)
        LoginThrottle.clear(self.user.username)
        return self.user


class NewPasswordChangeForm(StyledFormMixin, PasswordChangeForm):
    """Same rules as everywhere, plus: the new password must be different from the old (temporary) one."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_style()

    def clean(self):
        data = super().clean()
        new, old = data.get("new_password1"), data.get("old_password")
        if new and old and new == old:
            self.add_error("new_password1", "Your new password must be different from the temporary one.")
        return data
