from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class DoctorConfig(AppConfig):
    """Configuration of the doctor app."""

    name = "apps.doctor"
    verbose_name = _("Doctors")

    def ready(self) -> None:
        """Connect the signals that keep the specialization cache fresh."""
        from . import signals  # noqa: F401
