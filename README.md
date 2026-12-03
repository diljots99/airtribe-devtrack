# DevTrack

A small backend API for tracking engineering issues, like a stripped-down GitHub Issues. Reporters file issues; each issue has a status and a priority. Built with Django for the AirTribe Backend Python track (Module 6 core project).

Data is kept in two JSON files, `reporters.json` and `issues.json`, in the project folder. There is no database.

## Setup

Needs Python 3.12 or later (the repo pins 3.12.12 in `.python-version` for pyenv).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
export DJANGO_DEBUG=1   # local only; a deployment sets DJANGO_SECRET_KEY and DJANGO_ALLOWED_HOSTS instead
python manage.py runserver
```

The API is then at http://127.0.0.1:8000/api/. Without `DJANGO_DEBUG=1` or a `DJANGO_SECRET_KEY`, the project refuses to start, so it never runs in production with a made-up key.

Optional: set `DEVTRACK_DATA_DIR` to keep the two JSON files in another folder (the tests use this to work on a temporary copy).

## Test

```bash
DJANGO_DEBUG=1 python manage.py test issues
```

34 tests cover the classes, every endpoint, the error responses and the settings check.

## Endpoints

All requests and responses are JSON. Errors come back as `{"error": "<what went wrong>"}`. The trailing slash is optional (`/api/issues` works too). Ids must be positive whole numbers; text fields cannot be blank or only spaces.

### Reporters

| Method and URL | What it does | Success | Errors |
|---|---|---|---|
| `POST /api/reporters/` | Creates a reporter from `name`, `email`, `team` (and `id`, optional) | 201 with the saved reporter | 400 for bad JSON, a missing field, an empty name or team, an email without `@`, or an id already in use |
| `GET /api/reporters/` | Lists every reporter | 200 with a list | |
| `GET /api/reporters/?id=1` | Gets one reporter | 200 with the reporter | 404 `Reporter not found`; 400 if the id is not a number |

### Issues

| Method and URL | What it does | Success | Errors |
|---|---|---|---|
| `POST /api/issues/` | Creates an issue from `title`, `description`, `status`, `priority`, `reporter_id` (and `id`, optional) | 201 with the saved issue plus a `message` from `describe()` | 400 for bad JSON, a missing field, an empty title, a status or priority outside the allowed list, an id already in use, or a reporter that does not exist |
| `GET /api/issues/` | Lists every issue | 200 with a list | |
| `GET /api/issues/?id=1` | Gets one issue | 200 with the issue | 404 `Issue not found`; 400 if the id is not a number |
| `GET /api/issues/?status=open` | Lists issues with that status | 200 with a list (empty if none) | 400 if the status is not one of the four allowed |

Allowed values:

- status: `open`, `in_progress`, `resolved`, `closed`
- priority: `low`, `medium`, `high`, `critical`

The `message` depends on the priority:

- `critical` uses `CriticalIssue`: `[URGENT] <title>` plus "needs immediate attention"
- `low` uses `LowPriorityIssue`: `<title>` plus "low priority, handle when free"
- `medium` and `high` use `Issue`: `<title> [<priority>]`

### Try it in Postman

Import `docs/DevTrack.postman_collection.json` (File, Import). It has all 12 requests in order, including the ones that should fail, and a `baseUrl` variable set to `http://127.0.0.1:8000`. Run it on empty data files.

### Example with curl

```bash
curl -X POST http://127.0.0.1:8000/api/reporters/ -H 'Content-Type: application/json' \
  -d '{"id": 1, "name": "Asha Rao", "email": "asha@example.com", "team": "backend"}'

curl -X POST http://127.0.0.1:8000/api/issues/ -H 'Content-Type: application/json' \
  -d '{"id": 1, "title": "Login button not working on mobile", "description": "Users on iOS 17 cannot tap the login button", "status": "open", "priority": "critical", "reporter_id": 1}'
```

The second call returns 201 with the issue, a `created_at` time and `"message": "[URGENT] Login button not working on mobile ... needs immediate attention"`.

## Postman screenshots

Success: `POST /api/issues/` creates a critical issue and returns 201 with the `[URGENT]` message.

![Create issue returns 201](docs/postman-create-issue-201.png)

Failure: `GET /api/issues/?id=99` returns 404 `Issue not found`.

![Missing issue returns 404](docs/postman-issue-not-found-404.png)

## Design decision

**An issue must name a reporter that exists.** The brief stores `reporter_id` inside each issue (one reporter, many issues). Before saving an issue, the view checks that `reporters.json` has that id and returns 400 if not. Without this check the JSON files could hold issues that point at nobody, which a database foreign key would normally prevent. The same thinking is behind refusing a duplicate `id`: lookups by id must find exactly one record.

Two smaller choices:

- `id` is optional on POST. If it is left out, the next free number is used, so Postman users do not have to track ids by hand.
- Files are written to a temporary file first and then swapped in, so a crash during a write cannot leave half a JSON file. There is no lock, so two writes at the very same moment could lose one; a real database fixes that.

## Project layout

```
devtrack/
  manage.py
  devtrack/        settings.py, urls.py (sends /api/ to the issues app)
  issues/
    models.py      the OOP classes (BaseEntity, Reporter, Issue, CriticalIssue, LowPriorityIssue)
    views.py       the endpoints and the JSON file helpers
    urls.py        /api/reporters/ and /api/issues/
    tests.py
  docs/            Postman collection and screenshots
  reporters.json   data
  issues.json      data
```

## Requirement to code map

| Brief requirement | Where |
|---|---|
| Reporter with id, name, email, team | `issues/models.py`, `Reporter` |
| Issue with id, title, description, status, priority, reporter_id, created_at | `issues/models.py`, `Issue` (`created_at` is `str(datetime.now())`) |
| One reporter, many issues: `reporter_id` stored in the issue | `Issue.reporter_id`; checked in `views.issues` |
| Part A: abstract `BaseEntity` with `validate()` and `to_dict()`, both entities inherit it | `issues/models.py`, `BaseEntity` |
| Reporter validation: name not empty, email has `@` | `Reporter.validate` |
| Issue validation: title not empty, status and priority from the allowed lists | `Issue.validate` |
| Part B: `CriticalIssue` and `LowPriorityIssue` override `describe()` | `issues/models.py` |
| POST issue picks the subclass by priority and returns `describe()` as `message` | `views.issues` |
| Project `devtrack`, app `issues`, app in `INSTALLED_APPS` | `devtrack/settings.py` |
| `issues/urls.py` included from the main `urls.py` | `devtrack/urls.py`, `issues/urls.py` |
| Data in `issues.json` and `reporters.json` | `views.load`, `views.save` |
| `POST`, `GET`, `GET ?id=` for reporters | `views.reporters` |
| `POST`, `GET`, `GET ?id=`, `GET ?status=` for issues | `views.issues` |
| 201 on create, 400 `{"error": ...}` on validation failure, 404 `Issue not found` | `views.py`; tests in `issues/tests.py` |
| OOP classes in `issues/models.py`, not in `views.py` | `issues/models.py` |
| README: how to run, each endpoint, one design decision, Postman screenshots | this file |
