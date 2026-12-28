from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .languages import UI_LANGUAGES, label
from .models import EmailOTP, User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    ordering = ("email",)
    list_display = ("email", "display_name", "referred_by", "is_active", "is_staff", "date_joined")
    search_fields = ("email", "display_name", "referral_code")
    readonly_fields = ("referral_code",)
    raw_id_fields = ("referred_by",)
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Profile", {"fields": ("display_name", "ui_language")}),
        ("Referral", {"fields": ("referral_code", "referred_by")}),
        ("Feature flags", {"fields": ("feature_flags",)}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        # Clearing onboarded_at sends this user back through the welcome flow —
        # handy for re-testing it against a real account. Clearing
        # daily_limits_asked_at asks them again how much they want to study.
        (
            "Important dates",
            {"fields": ("last_login", "date_joined", "onboarded_at", "daily_limits_asked_at")},
        ),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "password1", "password2")}),
    )


    def formfield_for_dbfield(self, db_field, request, **kwargs):
        # The model field has no `choices` (see models.User.ui_language).
        if db_field.name == "ui_language":
            return forms.ChoiceField(choices=[(code, label(code)) for code in UI_LANGUAGES])
        return super().formfield_for_dbfield(db_field, request, **kwargs)


@admin.register(EmailOTP)
class EmailOTPAdmin(admin.ModelAdmin):
    list_display = ("email", "code", "created_at", "expires_at", "used_at", "attempt_count")
    search_fields = ("email",)
    readonly_fields = ("id", "code", "created_at", "expires_at", "used_at", "attempt_count")
