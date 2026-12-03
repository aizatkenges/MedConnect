from decouple import Csv, config

from settings.base import *  # noqa

DEBUG = False
ALLOWED_HOSTS = config("MEDCONNECT_ALLOWED_HOSTS", cast=Csv())

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": config("MEDCONNECT_POSTGRES_DB"),
        "USER": config("MEDCONNECT_POSTGRES_USER"),
        "PASSWORD": config("MEDCONNECT_POSTGRES_PASSWORD"),
        "HOST": config("MEDCONNECT_POSTGRES_HOST"),
        "PORT": config("MEDCONNECT_POSTGRES_PORT", cast=int),
    }
}
