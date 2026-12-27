from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User, LoginEvent


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    model = User

    list_display = [
        "__str__",
        "full_name",
        "email",
        "is_staff",
        "is_active",
    ]

    search_fields = [
        "phone",
        "full_name",
        "email",
    ]

    list_filter = [
        "is_staff",
        "is_superuser",
        "is_active",
    ]

    ordering = ["phone"]

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        if obj:
            fields += ("phone",)
            if not obj.phone:
                fields += ("email",)
        return fields

    # Explicitly list non-editable auto_now/auto_now_add fields here
    readonly_fields = (
        "created_at",
        "updated_at",
        "last_login",
    )

    fieldsets = (
        (None, {
            "fields": (
                "phone",
                "password",
            )
        }),
        ("Personal info", {
            "fields": (
                "full_name",
                "email",
                "birth_date",
                "profile_img",
            )
        }),
        ("Permissions", {
            "fields": (
                "is_active",
                "is_staff",
                "is_superuser",
                "groups",
                "user_permissions",
            )
        }),
        ("Important dates", {
            "fields": (
                "last_login",
                "created_at",
                "updated_at",
            )
        }),
    )

    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": (
                "phone",
                "email",
                "password1",
                "password2",
                "is_active",
                "is_staff",
            ),
        }),
    )


@admin.register(LoginEvent)
class LoginEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "kind", "ip_reference", "account_reference")
    list_filter = ("kind", "created_at")
    ordering = ("-created_at",)
    fields = ("created_at", "kind", "ip_key", "subject")
    readonly_fields = fields
    search_fields = ("^ip_key", "^subject")

    def ip_reference(self, event):
        return event.ip_key[:12]

    def account_reference(self, event):
        return event.subject[:12]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
