from decouple import config

ENV_ID = config("MEDCONNECT_ENV_ID", default="local")
SECRET_KEY = config("MEDCONNECT_SECRET_KEY")

