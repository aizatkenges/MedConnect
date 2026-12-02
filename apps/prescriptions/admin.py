from django.contrib import admin, messages

from .models import Medication, MedicationCategory, Prescription

@admin.register(Prescription)
class PrescriptionAdmin(admin.ModelAdmin):
    # Columns shown for each prescription in the admin list.
    list_display = (
        "id",
        "appointment",
        "created_at",
        "diagnosis",
    )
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
        ("Appointment", {
            "fields": ("appointment",),
        }),
        ("Prescription details", {
            "fields": ("diagnosis", "notes"),
        }),
        ("Record information", {
            "fields": ("id", "created_at"),
        }),
    )

    ordering = ("-created_at",)
    list_per_page = 25
    save_on_top = True


@admin.register(MedicationCategory)
class MedicationCategoryAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "is_active",
    )
    list_display_links = ("id", "name")
    list_editable = ("is_active",)

    readonly_fields = ("id",)

    # Search the category's own name and description.
    search_fields = (
        "name",
        "description",
    )

    list_filter = ("is_active",)

    fieldsets = (
        ("Category details", {
            "fields": ("name", "description"),
        }),
        ("Availability", {
            "fields": ("is_active",),
        }),
        ("Record information", {
            "fields": ("id",),
        }),
    )

    ordering = ("name",)
    list_per_page = 25
    actions = (
        "activate_categories",
        "deactivate_categories",
    )

    # These actions appear after selecting category rows.
    @admin.action(description="Activate selected categories")
    def activate_categories(self, request, queryset):
        updated_count = queryset.update(is_active=True)
        self.message_user(
            request,
            f"{updated_count} category/categories activated.",
            messages.SUCCESS,
        )

    @admin.action(description="Deactivate selected categories")
    def deactivate_categories(self, request, queryset):
        updated_count = queryset.update(is_active=False)
        self.message_user(
            request,
            f"{updated_count} category/categories deactivated.",
            messages.SUCCESS,
        )


@admin.register(Medication)
class MedicationAdmin(admin.ModelAdmin):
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

    # These filters use Medication, MedicationCategory, and Prescription fields.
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

    fieldsets = (
        ("Prescription and category", {
            "fields": ("prescription", "category"),
        }),
        ("Medication details", {
            "fields": (
                "name",
                "dosage",
                "frequency",
                "duration_days",
                "instructions",
            ),
        }),
        ("Record information", {
            "fields": ("id",),
        }),
    )

    ordering = ("name",)
    list_per_page = 25
    save_on_top = True