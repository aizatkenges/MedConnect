from decouple import config

ENV_ID = config("MEDCONNECT_ENV_ID", default="local")
SECRET_KEY = config("MEDCONNECT_SECRET_KEY")


REDIS_HOST = config(
    "MEDCONNECT_REDIS_HOST",
    default='127.0.0.1',
)

REDIS_PORT = config(
    "MEDCONNECT_REDIS_PORT",
    default=6379,
    cast=int,
)

REDIS_DB = config(
    "MEDCONNECT_REDIS_DB",
    default=0,
    cast=int,
)

REDIS_URL = (
    f"redis://{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}"
)

CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL

CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = ['json']
CELERY_RESULT_SERIALIZER = 'json'

DEFAULT_FROM_EMAIL = config(
    "MEDCONNECT_DEFAULT_FROM_EMAIL",
    default="noreply@medconnect.local",
)