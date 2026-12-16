from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin

from .models import (Aspect, AspectGrade, AuditLog, EnrolmentRecord, Evaluation, ExternalEvaluator, FollowThrough,
                     FollowThroughItem, Indicator, IndicatorRating, LessonIndicator, LessonObservation,
                     LessonRating, Profile, RecordCheck, RecordItem, Recommendation, School, StaffRecord,
                     StatusUpdate)

User = get_user_model()


class ProfileInline(admin.StackedInline):
    model = Profile
    can_delete = False


class UserAdminWithProfile(UserAdmin):
    inlines = [ProfileInline]


admin.site.unregister(User)
admin.site.register(User, UserAdminWithProfile)
for m in (School, Aspect, Indicator, Evaluation, ExternalEvaluator, AspectGrade, IndicatorRating,
          LessonIndicator, LessonObservation, LessonRating, RecordItem, RecordCheck, EnrolmentRecord, StaffRecord,
          Recommendation, StatusUpdate, FollowThrough, FollowThroughItem, AuditLog):
    admin.site.register(m)
