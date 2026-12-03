from django.apps import AppConfig


class AppointmentsConfig(AppConfig):
    name = 'apps.appointments'

    def ready(self) -> None:
        from . import signals  # noqa: F401
