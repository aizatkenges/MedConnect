from django.apps import AppConfig


class AppointmentsConfig(AppConfig):
    """Configuration of the appointments app."""

    name = "apps.appointments"

    def ready(self) -> None:
        """Connect the signals that keep the slots cache fresh."""
        from . import signals  # noqa: F401
