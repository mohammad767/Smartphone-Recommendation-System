from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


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


