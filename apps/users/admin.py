"""Admin site of the users app."""

from django.contrib import admin, messages
from django.contrib.admin import ModelAdmin, action, register
from django.db.models import QuerySet
from django.forms import ModelForm
from django.http import HttpRequest
from django.utils import timezone as django_timezone
from django.utils.html import format_html
from django.utils.translation import gettext, gettext_lazy, ngettext

from apps.users.caches import PreferredLanguageCache
from apps.users.models import Role, User


class SoftDeleteAdminMixin:
    """Show soft deleted rows in the admin and allow to restore them."""

    def get_queryset(self, request: HttpRequest) -> QuerySet:
        """Return all rows including the deleted ones."""
        queryset: QuerySet = self.model.all_objects.all()
        ordering = self.get_ordering(request)
        if ordering:
            queryset = queryset.order_by(*ordering)
        return queryset

    def delete_queryset(
        self, request: HttpRequest, queryset: QuerySet
    ) -> None:
        """Soft delete the selected rows."""
        queryset.update(deleted_at=django_timezone.now())

    @action(
        description=gettext_lazy("Restore selected objects"),
        permissions=("change",),
    )
    def restore_selected(
        self, request: HttpRequest, queryset: QuerySet
    ) -> None:
        """Return the selected soft deleted rows back."""
        count: int = queryset.filter(deleted_at__isnull=False).update(
            deleted_at=None
        )
        self.message_user(
            request,
            ngettext(
                "%(count)d object was restored.",
                "%(count)d objects were restored.",
                count,
            )
            % {"count": count},
            messages.SUCCESS,
        )


@register(User)
class UserAdmin(SoftDeleteAdminMixin, ModelAdmin):
    """Admin page of the users with search, filters and actions."""

    list_display = (
        "id",
        "email",
        "full_name",
        "role",
        "is_active",
        "status",
    )
    list_display_links = ("id", "email")
    list_filter = ("role", "is_active", "is_staff", "preferred_language")
    search_fields = ("id", "email", "first_name", "last_name", "phone")
    ordering = ("-id",)
    list_per_page = 50
    date_hierarchy = "created_at"
    filter_horizontal = ("user_permissions", "groups")
    readonly_fields = (
        "id",
        "last_login",
        "created_at",
        "updated_at",
        "deleted_at",
    )
    fieldsets = (
        (
            gettext_lazy("General information"),
            {
                "fields": (
                    "id",
                    "email",
                    "password",
                    ("first_name", "last_name"),
                    "phone",
                )
            },
        ),
        (
            gettext_lazy("Role and language"),
            {"fields": ("role", "preferred_language")},
        ),
        (
            gettext_lazy("Permissions"),
            {
                "fields": (
                    ("is_staff", "is_active", "is_superuser"),
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (
            gettext_lazy("Date and time information"),
            {
                "fields": (
                    "last_login",
                    "created_at",
                    "updated_at",
                    "deleted_at",
                )
            },
        ),
    )
    actions = (
        "deactivate_users",
        "make_doctors",
        "restore_selected",
    )

    def get_readonly_fields(
        self, request: HttpRequest, obj: User | None = None
    ) -> tuple[str, ...]:
        """Make the password read-only for an existing user."""
        if obj:
            return ("password",) + self.readonly_fields
        return self.readonly_fields

    def save_model(
        self, request: HttpRequest, obj: User, form: ModelForm, change: bool
    ) -> None:
        """Save the user, hash a new password and drop the cache."""
        if not change:
            obj.set_password(obj.password)
        super().save_model(request, obj, form, change)
        PreferredLanguageCache.delete(user_id=obj.pk)

    @admin.display(description=gettext_lazy("Status"))
    def status(self, instance: User) -> str:
        """Show in the list whether the user is deleted."""
        if instance.deleted_at:
            return format_html(
                '<span style="color: red;">{}</span>', gettext("Deleted")
            )
        return format_html(
            '<span style="color: green;">{}</span>', gettext("Not deleted")
        )

    @action(
        description=gettext_lazy("Deactivate selected users"),
        permissions=("change",),
    )
    def deactivate_users(
        self, request: HttpRequest, queryset: QuerySet[User]
    ) -> None:
        """Deactivate the selected users, except the current one."""
        count: int = queryset.exclude(pk=request.user.pk).update(
            is_active=False
        )
        self.message_user(
            request,
            ngettext(
                "%(count)d user was deactivated.",
                "%(count)d users were deactivated.",
                count,
            )
            % {"count": count},
            messages.SUCCESS,
        )

    @action(
        description=gettext_lazy("Make selected users doctors"),
        permissions=("change",),
    )
    def make_doctors(
        self, request: HttpRequest, queryset: QuerySet[User]
    ) -> None:
        """Give the doctor role to the selected users."""
        count: int = queryset.update(role=Role.DOCTOR)
        self.message_user(
            request,
            ngettext(
                "%(count)d user became a doctor.",
                "%(count)d users became doctors.",
                count,
            )
            % {"count": count},
            messages.SUCCESS,
        )
