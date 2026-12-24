# Event Registration System API

A production-grade, modular **Event Registration System** backend built with **Django 5.2**, **Django REST Framework**, **Simple JWT**, **drf-spectacular (OpenAPI/Swagger)**, and **PostgreSQL** (with SQLite as the default for zero-friction local development).

---

## 1. Project Overview

The Event Registration System enables users to discover published events, inspect real-time seat availability, register atomically without risk of overbooking, view their registration history, and cancel bookings. Event organizers can create, update, and safely cancel their own events, while administrators oversee users, events, and registrations via Django Admin and RBAC-protected endpoints.

## 2. Problem Statement

Basic event registration implementations commonly suffer from:
- **Overbooking race conditions** when multiple users submit registrations simultaneously for the last available seats.
- **Duplicate active registrations** caused by relying solely on application-level checks without database constraints.
- **Loss of historical records** when registrations are hard-deleted on cancellation or events are deleted.
- **Weak authorization**, exposing event modifications or private registration records to unauthorized users.

## 3. Project Objectives

1. Provide a clean, modular, RESTful backend API following separation of concerns and service-layer patterns.
2. Guarantee data integrity and prevent overbooking through atomic database transactions, locking, and partial unique constraints.
3. Enforce JWT authentication and role-based access control (`USER`, `ORGANIZER`, `ADMIN`) across all endpoints.
4. Preserve complete registration audit history across cancellations and re-registrations.
5. Deliver interactive OpenAPI/Swagger documentation and comprehensive automated tests (including concurrency tests).

## 4. Features

- **Humane API Landing Portal (`/`)**: Clean, responsive portal with dark/light mode support, live upcoming published events, seat availability pills, and direct links to Swagger UI, ReDoc, Admin Console, and Health Check (returns JSON index when `Accept: application/json`).
- **JWT Authentication & Security**: Register, login (with email), refresh token rotation with blacklisting, and authenticated profile retrieval.
- **Role-Based Access Control (RBAC)**: Strict enforcement for `USER`, `ORGANIZER`, and `ADMIN` roles; mass-assignment protection prevents self-assigning privileged roles on registration.
- **Event Discovery & Management**: Paginated event listings with filtering (`category`, `location`, `date`, `date_from`, `date_to`, `status`), title search (`search`), and date/title sorting (`ordering`).
- **Soft Cancellation & Lifecycle Guards**: Removing published events or events with registrations transitions them to `CANCELLED` rather than deleting records (re-deleting returns an idempotent `"This event is already cancelled."`). Empty `DRAFT` events can be removed cleanly; `COMPLETED` events cannot be deleted (`409 Conflict`) or reopened, and `PUBLISHED` events with confirmed registrations cannot revert to `DRAFT`.
- **Atomic Registration & Cancellation**: Service-layer transactions with row-level locking (`SELECT ... FOR UPDATE` on PostgreSQL; immediate write-lock serialization on SQLite) prevent overbooking.
- **Partial Unique Database Constraint**: Guarantees at most one `CONFIRMED` registration per `(user, event)` at the database level while permitting multiple `CANCELLED` history rows and re-registration.
- **Structured Error Handling**: Consistent `{ "success": false, "error": { "code", "message", "details" } }` JSON error payloads with accurate HTTP status codes (`400`, `401`, `403`, `404`, `409`, `429`).
- **Rate Limiting (Throttling)**: Global anonymous/user throttles plus dedicated `auth` and `registration` scopes.
- **Django Admin Console**: Organizer-scoped event and registration oversight, scoped user search/autocomplete for non-admin staff, colored role/status pills, live occupancy progress bars, bulk actions, search, and filters.
- **Interactive API Docs & CI**: OpenAPI 3 schema (`/api/schema/`), Swagger UI (`/api/docs/`), ReDoc (`/api/redoc/`), and GitHub Actions CI workflow (`.github/workflows/ci.yml`).

## 5. Technology Stack

| Layer | Technology |
| --- | --- |
| Language | Python 3.13 |
| Web Framework | Django 5.2 |
| REST API | Django REST Framework 3.16 |
| Database | PostgreSQL (production via `psycopg[binary]`), SQLite (local fallback) |
| Authentication | JWT via `djangorestframework-simplejwt` (with token rotation & blacklist) |
| Filtering | `django-filter` |
| CORS | `django-cors-headers` (explicit allowed origins) |
| API Documentation | `drf-spectacular` (OpenAPI 3.0 / Swagger UI / ReDoc) |
| Configuration | `python-dotenv` |
| Testing | Django `APITestCase` & `TransactionTestCase` (concurrent thread tests) |

## 6. System Architecture

The codebase separates configuration, domain apps, permissions, serializers, and transactional services:

```text
CodeAlpha_Event-Registration-System/
├── .github/workflows/
│   └── ci.yml               # GitHub Actions CI (check, migrations, OpenAPI, tests)
├── config/
│   ├── settings.py          # Env config, DATABASE_URL / PostgreSQL / SQLite, logging, JWT
│   ├── urls.py              # Root routes, portal, health check, Swagger/ReDoc
│   ├── views.py             # Humane landing portal & DB-aware health check
│   ├── exceptions.py        # Uniform structured JSON exception handler
│   ├── pagination.py        # Bounded page-number pagination
│   ├── asgi.py
│   └── wsgi.py
├── templates/
│   ├── index.html           # Responsive API landing portal (light/dark)
│   └── admin/base_site.html # Admin branding with API Portal & Swagger links
├── accounts/
│   ├── models.py            # Custom User (UUID PK, unique email, RBAC role)
│   ├── managers.py          # Custom UserManager (create_user, create_organizer, create_superuser)
│   ├── permissions.py       # IsActiveAuthenticated, IsAdminRole, IsOrganizerOrAdmin
│   ├── serializers.py       # Register, Login (single-pass JWT), Profile, UserSummary
│   ├── views.py             # Register, Login, Token Refresh, Profile
│   ├── admin.py             # UserAdmin with role badges & bulk actions
│   ├── urls.py
│   └── tests.py
├── events/
│   ├── management/commands/
│   │   └── seed_demo.py     # Idempotent sample data loader (optional)
│   ├── models.py            # Event model with CheckConstraints and indexes
│   ├── filters.py           # EventFilter (category, location, date range, status)
│   ├── permissions.py       # EventPermission (public read, organizer/admin write)
│   ├── serializers.py       # Shared read base, List, Detail, Write serializers
│   ├── services.py          # Shared annotated queryset + transactional event ops
│   ├── views.py             # EventViewSet with Swagger annotations
│   ├── admin.py             # Organizer-scoped EventAdmin with occupancy progress bar
│   ├── urls.py
│   └── tests.py
├── registrations/
│   ├── models.py            # Registration model with partial UniqueConstraint
│   ├── exceptions.py        # Domain exceptions (409 Conflict, 400 Bad Request)
│   ├── permissions.py       # IsRegistrationOwnerOrAdmin
│   ├── serializers.py       # RegistrationSerializer & embedded event summary
│   ├── services.py          # Atomic register/cancel with shared SQLite retry helper
│   ├── views.py             # Register, MyRegistrations, Detail, Cancel
│   ├── admin.py             # Organizer-scoped RegistrationAdmin with status badges
│   ├── urls.py
│   └── tests.py
├── LICENSE
├── manage.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## 7. Database Schema & Relationships

```mermaid
erDiagram
    USERS {
        uuid id PK
        string username UK
        string email UK
        string password
        string first_name
        string last_name
        string role "USER | ORGANIZER | ADMIN"
        boolean is_active
        boolean is_staff
        datetime date_joined
    }

    EVENTS {
        uuid id PK
        string title
        text description
        string category
        string venue
        string location
        datetime start_datetime
        datetime end_datetime
        datetime registration_deadline
        int capacity "CHECK >= 1"
        uuid organizer_id FK
        string status "DRAFT | PUBLISHED | CANCELLED | COMPLETED"
        datetime created_at
        datetime updated_at
    }

    REGISTRATIONS {
        uuid id PK
        uuid user_id FK
        uuid event_id FK
        datetime registration_date
        string status "CONFIRMED | CANCELLED"
        datetime updated_at
    }

    USERS ||--o{ EVENTS : organizes
    USERS ||--o{ REGISTRATIONS : makes
    EVENTS ||--o{ REGISTRATIONS : receives
```

### Key Database Constraints & Indexes
- `users`: Unique indexes on `email` and `username`; composite index on `(role, is_active)`.
- `events`:
  - `chk_event_end_after_start`: `end_datetime > start_datetime`
  - `chk_event_deadline_lte_start`: `registration_deadline <= start_datetime`
  - `chk_event_capacity_positive`: `capacity >= 1`
  - Composite indexes on `(status, start_datetime)`, `(category, status)`, `(location, status)`, `(organizer, status)`.
- `registrations`:
  - `unique_active_user_event_registration`: **Conditional unique constraint** on `(user, event)` WHERE `status = 'CONFIRMED'`.
  - Composite indexes on `(user, status)`, `(event, status)`, `(user, event, status)`.
  - `available_seats` is computed dynamically from `capacity - confirmed_count` via queryset annotations (avoiding stale counters and N+1 queries).

## 8. API Endpoint Reference

### Health & Documentation
| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/` | Public | API landing portal (HTML in browser, JSON index with `Accept: application/json`) |
| `GET` | `/api/health/` | Public | Service health check (includes database connectivity ping) |
| `GET` | `/api/schema/` | Public | OpenAPI 3.0 schema (JSON/YAML) |
| `GET` | `/api/docs/` | Public | Interactive Swagger UI |
| `GET` | `/api/redoc/` | Public | ReDoc API documentation |

### Authentication
| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/api/auth/register/` | Public | Register a new `USER` account |
| `POST` | `/api/auth/login/` | Public | Obtain JWT access & refresh tokens |
| `POST` | `/api/auth/token/refresh/` | Public | Refresh access token (rotates refresh token) |
| `GET` | `/api/auth/profile/` | Bearer | Retrieve authenticated user profile |

### Events
| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/events/` | Public* | Paginated list of published events (filter, search, sort) |
| `GET` | `/api/events/{id}/` | Public* | Full event details with organizer & seat availability |
| `POST` | `/api/events/` | Organizer / Admin | Create a new event |
| `PUT` | `/api/events/{id}/` | Owner / Admin | Replace an event |
| `PATCH` | `/api/events/{id}/` | Owner / Admin | Partially update an event |
| `DELETE` | `/api/events/{id}/` | Owner / Admin | Soft-cancel event (or delete empty draft) |

\* Authenticated organizers also see their own non-published events; admins see all events.

**Query Parameters for `GET /api/events/`**:
- `category` (case-insensitive exact match)
- `location` (case-insensitive substring match)
- `date` (`YYYY-MM-DD`, matches `start_datetime` date)
- `date_from` / `date_to` (ISO-8601 datetime range)
- `status` (`DRAFT`, `PUBLISHED`, `CANCELLED`, `COMPLETED` — scoped by role)
- `search` (event title search)
- `ordering` (`start_datetime`, `-start_datetime`, `registration_deadline`, `created_at`, `title`)
- `page` & `page_size` (default `10`, max `100`)

### Registrations
| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/api/events/{id}/register/` | Bearer | Atomically register for an event |
| `GET` | `/api/registrations/my/` | Bearer | List authenticated user's registrations (`?status=`); includes `is_event_cancelled` |
| `GET` | `/api/registrations/{id}/` | Owner / Admin | View registration details (includes `is_event_cancelled` flag) |
| `DELETE` | `/api/registrations/{id}/cancel/` | Owner / Admin | Cancel registration & release seat (preserves history) |

## 9. Authentication Instructions

1. Register a user via `POST /api/auth/register/` (assigns `USER` role).
2. Log in via `POST /api/auth/login/` with `email` and `password` to receive `access` and `refresh` JWT tokens.
3. Attach the access token on protected endpoints:
   ```http
   Authorization: Bearer <your_access_token>
   ```
4. When the access token expires, call `POST /api/auth/token/refresh/` with `{"refresh": "<your_refresh_token>"}`. Rotation is enabled, so save the returned new refresh token (the previous one is blacklisted).

To promote a user to `ORGANIZER` (for creating/managing events), use **Django Admin** (`/admin/`) or run:
```bash
python manage.py shell -c "from accounts.models import User; u = User.objects.get(email='organizer@example.com'); u.role = User.Role.ORGANIZER; u.save()"
```

## 10. Installation & Setup

### Prerequisites
- **Python 3.10+** (developed & tested on **Python 3.13**; use `python3` instead of `python` on Linux/macOS if needed)
- **Git**
- *(Optional)* **PostgreSQL 14+** (if not using the default SQLite local database)

```bash
# 1. Clone the repository and enter the project directory
git clone https://github.com/taskheer96/CodeAlpha_Event-Registration-System.git
cd CodeAlpha_Event-Registration-System

# 2. Create and activate a virtual environment
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# If PowerShell blocks script activation, run commands directly with:
# .\.venv\Scripts\python.exe manage.py <command>

# Linux / macOS
# source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create your local .env file from the template (required!)
# Windows (PowerShell)
Copy-Item .env.example .env
# Linux / macOS
# cp .env.example .env
```

> **Important:** Because `DJANGO_DEBUG` defaults to `False` (fail-closed security), Django commands (`migrate`, `runserver`, `test`) **require** a `.env` file copied from `.env.example` (or setting `DJANGO_DEBUG=True` in your environment). For production, generate a strong random `DJANGO_SECRET_KEY`:
> ```bash
> python -c "import secrets; print(secrets.token_urlsafe(50))"
> ```

## 11. Environment Configuration

Key variables in `.env`:

| Variable | Description | Default |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Strong random secret, min 32 chars (required when `DJANGO_DEBUG=False`) | Local dev fallback only when `DEBUG=True` |
| `DJANGO_DEBUG` | Enable debug mode (`False` by default, fail-closed) | `False` |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated allowed hostnames | `localhost,127.0.0.1,testserver` |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated trusted HTTPS origins for production forms/admin | Empty |
| `DATABASE_URL` | Full PostgreSQL connection URL (takes precedence if set) | Empty |
| `DB_ENGINE` | `postgresql` or `sqlite` | `sqlite` |
| `DB_NAME` / `DB_USER` / `DB_PASSWORD` / `DB_HOST` / `DB_PORT` | PostgreSQL connection details | — |
| `CORS_ALLOWED_ORIGINS` | Comma-separated explicit origins | `http://localhost:3000,http://127.0.0.1:3000` |
| `JWT_ACCESS_TOKEN_LIFETIME_MINUTES` | Access token TTL | `30` |
| `JWT_REFRESH_TOKEN_LIFETIME_DAYS` | Refresh token TTL | `7` |

### Switching from SQLite to PostgreSQL
1. Create a PostgreSQL database (e.g., `event_registration_db`).
2. In `.env`, set either:
   - `DATABASE_URL=postgresql://<user>:<password>@<host>:5432/event_registration_db?sslmode=require`, **or**
   - `DB_ENGINE=postgresql` along with `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, and `DB_PORT`.
3. Run `python manage.py migrate`.

## 12. Migration Instructions

Ensure `.env` is in place first (see Section 10), then run:

```bash
python manage.py migrate
python manage.py createsuperuser

# Optional (local demo only — do NOT run in production):
# Loads sample organizer, attendee, and upcoming events; prints demo credentials to stdout.
python manage.py seed_demo
```

## 13. Server Execution Commands

```bash
python manage.py runserver
```

- Landing Portal: `http://127.0.0.1:8000/`
- API Base URL: `http://127.0.0.1:8000/api/`
- Django Admin: `http://127.0.0.1:8000/admin/`

## 14. Testing Instructions

With `.env` configured (or `DJANGO_DEBUG=True` set in the shell), run:

```bash
python manage.py test --verbosity=2
```

All **54 automated tests** cover authentication, token rotation/blacklisting, deactivated-user JWT rejection, oversized-password DoS guards, role escalation prevention, admin action permissions, scoped admin autocomplete, the Admin Add Event page, event filtering/searching/sorting, ownership permissions, lifecycle status guards, capacity enforcement (API, model `clean()`, and DB constraint), duplicate prevention, cancellation & re-registration history, `is_event_cancelled`, soft-cancellation & idempotent re-delete messaging, completed-event protection, landing portal & DB health check, OpenAPI schema/docs (pinned ReDoc v2.5.4 & Swagger UI v5), security headers/CORS, and **multi-threaded concurrent registration overbooking prevention**.

## 15. API Documentation URL

- **Swagger UI**: `http://127.0.0.1:8000/api/docs/`
- **ReDoc**: `http://127.0.0.1:8000/api/redoc/`
- **OpenAPI Schema**: `http://127.0.0.1:8000/api/schema/`

## 16. Example API Workflows

> **Note:** The multi-line `curl` examples below use bash/zsh `\` line continuations. On Windows PowerShell, use `curl.exe` on a single line or replace `\` with backticks (`` ` ``) — or test directly in **Swagger UI** (`/api/docs/`).

### Register & Login
```bash
curl -X POST http://127.0.0.1:8000/api/auth/register/ \
  -H "Content-Type: application/json" \
  -d '{
    "username": "jane_doe",
    "email": "jane@example.com",
    "first_name": "Jane",
    "last_name": "Doe",
    "password": "StrongPassword!123",
    "password_confirm": "StrongPassword!123"
  }'

curl -X POST http://127.0.0.1:8000/api/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email": "jane@example.com", "password": "StrongPassword!123"}'
```

### Discover Events
```bash
curl "http://127.0.0.1:8000/api/events/?category=Technology&location=Bengaluru&search=Summit&ordering=start_datetime"
```

### Register, List & Cancel
```bash
# Register for an event
curl -X POST http://127.0.0.1:8000/api/events/<EVENT_UUID>/register/ \
  -H "Authorization: Bearer <ACCESS_TOKEN>"

# View my confirmed registrations
curl "http://127.0.0.1:8000/api/registrations/my/?status=CONFIRMED" \
  -H "Authorization: Bearer <ACCESS_TOKEN>"

# Cancel registration (seat released, record preserved)
curl -X DELETE http://127.0.0.1:8000/api/registrations/<REG_UUID>/cancel/ \
  -H "Authorization: Bearer <ACCESS_TOKEN>"
```

## 17. Future Enhancements

- Asynchronous email confirmation & event reminder notifications (Celery + Redis).
- QR-coded ticket generation and check-in endpoint for organizers.
- Waitlist queue with automatic seat promotion on cancellation.
- Docker / `docker-compose.yml` setup bundling Django, Gunicorn, and PostgreSQL.
- Event banner image uploads with strict MIME/size validation.

## 18. License

Released under the [MIT License](LICENSE).
