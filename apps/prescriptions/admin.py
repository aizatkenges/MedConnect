from django.contrib import admin, messages
from django.db import transaction
from django.db.models import Count, QuerySet
from django.forms import ModelForm
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from .caches import ActiveMedicationCategoriesCacheAccessor
from .models import Medication, MedicationCategory, Prescription


class MedicationInline(admin.TabularInline):
    """Edit the medications on the page of their prescription."""

    model = Medication
    extra = 0
    fields = ("name", "category", "dosage", "frequency", "duration_days")
    autocomplete_fields = ("category",)


@admin.register(Prescription)
class PrescriptionAdmin(admin.ModelAdmin):
    """Admin page of the prescriptions."""

    # Columns shown for each prescription in the admin list.
    list_display = (
        "id",
        "appointment",
        "created_at",
        "diagnosis",
        "medications_count",
    )
    inlines = (MedicationInline,)
    raw_id_fields = ("appointment",)
    list_display_links = ("id", "appointment")

    # Django creates the ID and timestamp, so don't allow editing them.
    readonly_fields = ("id", "created_at")

    # Search only fields on Prescription.
    search_fields = (
        "diagnosis",
        "notes",
    )

    # Filter prescriptions by their own creation date.
    list_filter = ("created_at",)
    date_hierarchy = "created_at"

    # Group fields on the prescription edit page.
    fieldsets = (
        (
            _("Appointment"),
            {
                "fields": ("appointment",),
            },
        ),
        (
            _("Prescription details"),
            {
                "fields": ("diagnosis", "notes"),
            },
        ),
        (
            _("Record information"),
            {
                "fields": ("id", "created_at"),
            },
        ),
    )

    ordering = ("-created_at",)
    list_per_page = 25
    save_on_top = True

    def get_queryset(self, request: HttpRequest) -> QuerySet[Prescription]:
        """Count the medications of every row with one query."""
        return (
            super()
            .get_queryset(request)
            .annotate(medications_count=Count("medications"))
        )

    @admin.display(description=_("Medications"), ordering="medications_count")
    def medications_count(self, obj: Prescription) -> int:
        """Return the number of medications in the prescription."""
        return obj.medications_count


@admin.register(MedicationCategory)
class MedicationCategoryAdmin(admin.ModelAdmin):
    """Admin page of the medication categories."""

    list_display = (
        "id",
        "name",
        "is_active",
    )
    list_display_links = ("id", "name")

    # Change category availability directly from the admin list.
    list_editable = ("is_active",)

    readonly_fields = ("id",)

    # Search the category's own name and description.
    search_fields = (
        "name",
        "description",
    )

    list_filter = ("is_active",)

    fieldsets = (
        (
            _("Category details"),
            {
                "fields": ("name", "description"),
            },
        ),
        (
            _("Availability"),
            {
                "fields": ("is_active",),
            },
        ),
        (
            _("Record information"),
            {
                "fields": ("id",),
            },
        ),
    )

    ordering = ("name",)
    list_per_page = 25
    actions = (
        "activate_categories",
        "deactivate_categories",
    )

    def save_model(
        self,
        request: HttpRequest,
        obj: MedicationCategory,
        form: ModelForm,
        change: bool,
    )-> None:
        """Clear the active category cache after saving."""
        super().save_model(request, obj, form, change)
        transaction.on_commit(ActiveMedicationCategoriesCacheAccessor.delete)

    def delete_model(
        self,
        request: HttpRequest,
        obj: MedicationCategory,
    ) -> None:
        """Clear the active category cache after deleting one category."""
        super().delete_model(request, obj)
        transaction.on_commit(ActiveMedicationCategoriesCacheAccessor.delete)

    def delete_queryset(
        self,
        request: HttpRequest,
        queryset: QuerySet[MedicationCategory],
    ) -> None:
        """Clear the active category cache after bulk deletion."""
        super().delete_model(request, queryset)
        transaction.on_commit(ActiveMedicationCategoriesCacheAccessor.delete)

    # These actions appear after selecting category rows.
    @admin.action(description=_("Activate selected categories"))
    def activate_categories(
        self, request: HttpRequest, queryset: QuerySet[MedicationCategory]
    ) -> None:
        """Make the selected categories active."""
        updated_count = queryset.update(is_active=True)
        transaction.on_commit(ActiveMedicationCategoriesCacheAccessor.delete)

        # Pick the translated message based on the number of rows updated.
        message = ngettext(
            "%(count)d category activated.",
            "%(count)d categories activated.",
            updated_count,
        ) % {"count": updated_count}

        self.message_user(request, message, messages.SUCCESS)

    @admin.action(description=_("Deactivate selected categories"))
    def deactivate_categories(
        self, request: HttpRequest, queryset: QuerySet[MedicationCategory]
    ) -> None:
        """Make the selected categories inactive."""
        updated_count = queryset.update(is_active=False)
        transaction.on_commit(ActiveMedicationCategoriesCacheAccessor.delete)

        message = ngettext(
            "%(count)d category deactivated.",
            "%(count)d categories deactivated.",
            updated_count,
        ) % {"count": updated_count}

        self.message_user(request, message, messages.SUCCESS)


@admin.register(Medication)
class MedicationAdmin(admin.ModelAdmin):
    """Admin page of the medications."""

    list_display = (
        "id",
        "name",
        "category",
        "prescription",
        "dosage",
        "frequency",
        "duration_days",
    )
    list_display_links = ("id", "name")

    readonly_fields = ("id",)

    # Search medication fields and fields on the two related models
    # that are also part of the prescriptions app.
    search_fields = (
        "name",
        "dosage",
        "frequency",
        "instructions",
        "category__name",
        "prescription__diagnosis",
        "prescription__notes",
    )

    # Filters use fields of the medication and the related models.
    list_filter = (
        "category",
        "prescription__created_at",
    )

    # Both related models have search_fields in their admin classes.
    autocomplete_fields = (
        "category",
        "prescription",
    )

    # Load these related objects together for the medication list.
    list_select_related = (
        "category",
        "prescription",
    )

    # Translate the section titles on the medication edit page.
    fieldsets = (
        (
            _("Prescription and category"),
            {
                "fields": ("prescription", "category"),
            },
        ),
        (
            _("Medication details"),
            {
                "fields": (
                    "name",
                    "dosage",
                    "frequency",
                    "duration_days",
                    "instructions",
                ),
            },
        ),
        (
            _("Record information"),
            {
                "fields": ("id",),
            },
        ),
    )

    ordering = ("name",)
    list_per_page = 25
    save_on_top = True
