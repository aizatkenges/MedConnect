# MedConnect

MedConnect is a REST API for a medical clinic. Patients book visits to doctors,
doctors write prescriptions, and patients leave reviews after a completed visit.

Final project for the course **Backend Framework: Django** (KBTU, 2026).

## Tech stack

| Part | Tool |
|---|---|
| Framework | Django, Django REST Framework |
| Auth | JWT (djangorestframework-simplejwt), custom `User` model |
| Database | SQLite (local), PostgreSQL (prod) |
| Cache and rate limit | Redis (django-redis) |
| Background tasks | Celery + Celery Beat, Redis as the broker |
| Filters | django-filter |
| Languages | English (default), Russian, Kazakh |
| Linter | ruff |

## ER diagram

![ER diagram](docs/erd.png)

| App | Models |
|---|---|
| `users` | `User` (email login, role: patient / doctor / admin, preferred language, soft delete) |
| `doctor` | `Specialization`, `DoctorProfile`, `DoctorSchedule` |
| `appointments` | `Appointment` (pending → confirmed → completed, or cancelled) |
| `prescriptions` | `Prescription` (one per appointment), `MedicationCategory`, `Medication` |
| `reviews` | `Review` (one per completed appointment, rating 1–5) |

## Project structure

```
MedConnect/
├── apps/
│   ├── common/          # shared code (pagination)
│   ├── users/           # custom user, JWT, language middleware, rate limit decorator
│   ├── doctor/          # doctors, specializations, schedules
│   ├── appointments/    # booking, available slots, status changes
│   ├── prescriptions/   # prescriptions, medications, categories
│   └── reviews/         # reviews and ratings
├── settings/
│   ├── base.py          # shared settings
│   ├── conf.py          # reads .env with python-decouple
│   ├── celery.py        # Celery app
│   ├── urls.py
│   └── env/
│       ├── local.py     # DEBUG, SQLite, console e-mail
│       └── prod.py      # PostgreSQL, ALLOWED_HOSTS from .env
├── docs/erd.png
├── manage.py
├── requirements.txt     # -r requirements/dev.txt
└── requirements/
    ├── base.txt         # shared packages, pinned versions
    ├── dev.txt          # base + ruff
    └── prod.txt         # base + psycopg
```

Every app keeps its own layers: `models.py`, `serializers.py`, `permissions.py`,
`services.py` (business logic), `tasks.py` (Celery), `admin.py`, `locale/`,
`management/commands/` (seed) and `tests.py`.

## Setup

### 1. Clone and install

```bash
git clone https://github.com/aizatkenges/MedConnect.git
cd MedConnect
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux
pip install -r requirements.txt          # local
# pip install -r requirements/prod.txt   # production
```

### 2. Create `.env` in the project root

```env
MEDCONNECT_ENV_ID=local
MEDCONNECT_SECRET_KEY=change-me
MEDCONNECT_REDIS_HOST=127.0.0.1
MEDCONNECT_REDIS_PORT=6379
MEDCONNECT_REDIS_DB=0
MEDCONNECT_DEFAULT_FROM_EMAIL=noreply@medconnect.local
```

For `prod` also add `MEDCONNECT_ALLOWED_HOSTS` and the `MEDCONNECT_POSTGRES_*`
variables (`DB`, `USER`, `PASSWORD`, `HOST`, `PORT`).

### 3. Start Redis

```bash
docker run -d --name medconnect-redis -p 6379:6379 redis:7
redis-cli ping        # PONG
```

### 4. Database, demo data and server

```bash
python manage.py migrate
python manage.py seed_all
python manage.py createsuperuser
python manage.py runserver
```

### 5. Celery (two more terminals)

```bash
celery -A settings worker --loglevel=info --pool=solo   # --pool=solo on Windows
celery -A settings beat --loglevel=info
```

In the local settings e-mails are printed to the **worker** terminal, not sent.

## Seed commands

`seed_all` runs the seed command of every app in the right order, because each
app uses the data of the apps before it:

| Order | Command | Creates |
|---|---|---|
| 1 | `seed_users` | patients, doctors, admins (`--patients`, `--doctors`, `--admins`, `--clear`) |
| 2 | `seed_doctors` | specializations, a profile for every doctor user, working hours Mon–Fri (`--clear`) |
| 3 | `seed_appointments` | more demo doctors and patients, appointments in every status |
| 4 | `seed_prescriptions` | categories, a prescription for every completed visit, 1–3 medications each (`--clear`) |
| 5 | `seed_reviews` | reviews for about 80% of completed visits (`--clear`) |

Running a seed command twice does not create duplicates.

## Authentication

1. `POST /api/v1/users/register` — create an account.
2. `POST /api/v1/users/login` — the tokens come in the **response headers**
   `X-Access-Token` and `X-Refresh-Token`, the body has only the user data.
3. Send the access token in every request: `Authorization: Bearer <access token>`.
4. The access token lives **15 minutes**, the refresh token **1 day**.
   `POST /api/v1/users/token/refresh` with `{"refresh": "..."}` returns a new
   access token in the `X-Access-Token` header.

By default every endpoint needs a token (`IsAuthenticated`). Open endpoints set
their own permission classes.

## API endpoints

All URLs start with `/api/v1/` and have no `/` at the end (except the user list).
List endpoints are paginated: `?page=2&page_size=20` (max 100). The answer has
`count`, `total_pages`, `page`, `page_size`, `next`, `previous` and `results`.

### users — `/api/v1/users`

| Method | URL | Who | What it does |
|---|---|---|---|
| POST | `/register` | everyone | Create an account (3 requests / min per IP) |
| POST | `/login` | everyone | Tokens in headers (5 requests / min per IP) |
| POST | `/token/refresh` | everyone | New access token in a header (10 / min per IP) |
| GET, PATCH | `/me` | logged in | Own profile, change name, phone, preferred language |
| GET | `` | admin | All users |
| GET, PUT, PATCH, DELETE | `/<id>` | owner or admin | One user; DELETE is a soft delete |

### doctor — `/api/v1`

| Method | URL | Who | What it does |
|---|---|---|---|
| GET | `/specializations` | everyone | All specializations (cached in Redis, `?search=`) |
| POST | `/specializations` | admin | Create a specialization (name unique, any letter case) |
| GET, PUT, PATCH, DELETE | `/specializations/<id>` | everyone / admin | One specialization |
| GET | `/doctors` | everyone | Doctors with nested user and specialization, `average_rating`, `completed_visits`; filters `?specialization=`, `?consultation_price__gte=`, `?experience_years__gte=`, `?search=` |
| POST | `/doctors` | admin | Create a profile for a user with the doctor role |
| GET, PUT, PATCH | `/doctors/<id>` | everyone / the doctor or admin | One doctor |
| DELETE | `/doctors/<id>` | admin | Delete a profile |
| GET | `/doctors/me` | doctor | Own profile |
| GET | `/doctors/<id>/schedule` | everyone | Working week of one doctor, Monday first |
| GET, POST | `/schedules` | everyone / doctor, admin | Working hours (`?doctor=`, `?day_of_week=`); no overlap, start < end |
| GET, PUT, PATCH, DELETE | `/schedules/<id>` | everyone / owner doctor or admin | One time range; the doctor gets an e-mail on changes |

### appointments — `/api/v1/appointments`

| Method | URL | Who | What it does |
|---|---|---|---|
| GET, POST | `` | logged in | Own appointments / book a visit |
| GET, PUT, PATCH, DELETE | `/<id>` | patient, doctor of the visit, admin | One appointment |
| GET | `/available-slots?doctor=<id>&date=<date>` | logged in | Free 30-minute slots (cached in Redis) |
| POST | `/<id>/confirm` | doctor | pending → confirmed |
| POST | `/<id>/complete` | doctor | confirmed → completed |
| POST | `/<id>/cancel` | patient or doctor of the visit | Cancel and free the slot |

### prescriptions — `/api/v1`

| Method | URL | Who | What it does |
|---|---|---|---|
| GET, POST | `/prescriptions` | patient, doctor, admin | Own prescriptions / the doctor writes one for a visit |
| GET, PUT, PATCH, DELETE | `/prescriptions/<id>` | patient, doctor of the visit, admin | One prescription with medications and `medications_count` |
| GET | `/prescriptions/<id>/medications` | patient, doctor of the visit, admin | Medications of a prescription |
| GET, POST | `/medications` | patient, doctor, admin | Medications (filter `?category=`) |
| GET, PUT, PATCH, DELETE | `/medications/<id>` | patient, doctor of the visit, admin | One medication |
| GET, POST | `/categories` | logged in / admin | Medication categories (filter `?is_active=`) |
| GET | `/categories/active` | logged in | Active categories (cached in Redis) |
| GET, PUT, PATCH, DELETE | `/categories/<id>` | logged in / admin | One category |

### reviews — `/api/v1/reviews`

| Method | URL | Who | What it does |
|---|---|---|---|
| GET | `` | everyone | Reviews with nested doctor (filters `?appointment__doctor=`, `?rating__gte=`) |
| POST | `` | patient | Review own completed visit, one per visit (5 / min) |
| GET, PUT, PATCH, DELETE | `/<id>` | everyone / author or admin | One review |

## Redis

| Use | Where |
|---|---|
| Rate limit decorator `@rate_limit(scope, requests, period)`, scope is `user`, `ip` or `user_or_ip` → `429 Too Many Requests` | `apps/users/decorators.py`, used in every app |
| Preferred language of the user, read by the middleware on every request | `apps/users/caches.py`, `apps/users/middleware.py` |
| Free slots of a doctor for a day | `apps/appointments/services.py` |
| List of specializations | `apps/doctor/caches.py` |
| Active medication categories | `apps/prescriptions/caches.py` |
| One reminder per medication per day | `apps/prescriptions/tasks.py` |

## Celery tasks

| App | On demand (`.delay()`) | Periodic (Celery Beat) |
|---|---|---|
| users | welcome e-mail, account deleted e-mail | `anonymize_deleted_users` — every day 03:00 |
| doctor | working hours changed | `send_weekly_schedule_summaries` — Sunday 18:00 |
| appointments | new appointment for the doctor, status change for the patient | `send_appointment_reminders` — every day 08:00 |
| prescriptions | new prescription, new medication | `send_daily_medication_reminders` — every day 09:00 |
| reviews | new review for the doctor | `calculate_weekly_doctor_ratings` (e-mail with the weekly rating) — Monday 00:00 |

E-mails are sent in the preferred language of the receiver.

## Languages

English is the default. Russian (`ru`) and Kazakh (`kk`) translations are in
`apps/<app>/locale/`. The language comes from:

1. `preferred_language` of the logged-in user (from Redis, set by `UserLanguageMiddleware`);
2. otherwise the `Accept-Language` header.

After changing a `.po` file:

```bash
python manage.py compilemessages
```

## Tests and linter

```bash
python manage.py test        # Redis must be running
ruff check .
```

## Team

| Developer | Part |
|---|---|
| Aizat Kenges (team lead) | project setup and settings, prescriptions, doctor, Actarum |
| Zhasmin Tursunova | users: custom user, JWT, language middleware, rate limit |
| [Murat Yerassyl] | appointments |
| [Abdykadyr Serzhan] | reviews |
