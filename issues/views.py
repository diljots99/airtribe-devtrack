import json
import os

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from issues.models import STATUSES, CriticalIssue, Issue, LowPriorityIssue, Reporter

REPORTER_FIELDS = ('name', 'email', 'team')
ISSUE_FIELDS = ('title', 'description', 'status', 'priority', 'reporter_id')


# ---- JSON file storage ----

def load(filename):
    path = settings.DATA_DIR / filename
    if not path.exists():
        return []
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def save(filename, records):
    # Write to a temp file, then swap it in, so a crash never leaves half a file.
    # ponytail: no lock, two writes at the same moment can lose one; use a database for real traffic.
    path = settings.DATA_DIR / filename
    tmp = path.with_suffix('.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(records, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


# ---- helpers ----

def respond(data, status=200):
    # ensure_ascii=False keeps the em dash in describe() and non-English titles readable.
    return JsonResponse(data, status=status, safe=False, json_dumps_params={'ensure_ascii': False})


def error(message, status):
    return respond({'error': message}, status)


def read_body(request, fields):
    """Return the request's JSON object, or raise ValueError with a client-facing message."""
    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError('Request body must be valid JSON')
    if not isinstance(data, dict):
        raise ValueError('Request body must be a JSON object')
    missing = [name for name in fields if name not in data]
    if missing:
        raise ValueError(f"Missing field(s): {', '.join(missing)}")
    return data


def next_id(records):
    return max((r['id'] for r in records), default=0) + 1


def list_or_get_one(request, records, label):
    """GET handler shared by both resources: ?id=N returns one record, otherwise all."""
    raw_id = request.GET.get('id')
    if raw_id is None:
        return respond(records)
    try:
        wanted = int(raw_id)
    except ValueError:
        return error('id must be an integer', 400)
    for record in records:
        if record['id'] == wanted:
            return respond(record)
    return error(f'{label} not found', 404)


# ---- endpoints ----

@csrf_exempt
@require_http_methods(['GET', 'POST'])
def reporters(request):
    records = load('reporters.json')
    if request.method == 'GET':
        return list_or_get_one(request, records, 'Reporter')

    try:
        data = read_body(request, REPORTER_FIELDS)
        reporter = Reporter(
            id=data.get('id', next_id(records)),
            name=data['name'],
            email=data['email'],
            team=data['team'],
        )
        reporter.validate()
    except ValueError as e:
        return error(str(e), 400)
    if any(r['id'] == reporter.id for r in records):
        return error(f'Reporter with id {reporter.id} already exists', 400)

    records.append(reporter.to_dict())
    save('reporters.json', records)
    return respond(reporter.to_dict(), 201)


@csrf_exempt
@require_http_methods(['GET', 'POST'])
def issues(request):
    records = load('issues.json')
    if request.method == 'GET':
        status = request.GET.get('status')
        if status is None:
            return list_or_get_one(request, records, 'Issue')
        if status not in STATUSES:
            return error(f"Status must be one of: {', '.join(STATUSES)}", 400)
        return respond([r for r in records if r['status'] == status])

    try:
        data = read_body(request, ISSUE_FIELDS)
        # Pick the class by priority; each one describes itself differently.
        if data['priority'] == 'critical':
            issue_class = CriticalIssue
        elif data['priority'] == 'low':
            issue_class = LowPriorityIssue
        else:
            issue_class = Issue
        issue = issue_class(
            id=data.get('id', next_id(records)),
            title=data['title'],
            description=data['description'],
            status=data['status'],
            priority=data['priority'],
            reporter_id=data['reporter_id'],
        )
        issue.validate()
    except ValueError as e:
        return error(str(e), 400)
    if any(r['id'] == issue.id for r in records):
        return error(f'Issue with id {issue.id} already exists', 400)
    if not any(r['id'] == issue.reporter_id for r in load('reporters.json')):
        return error(f'Reporter with id {issue.reporter_id} does not exist', 400)

    records.append(issue.to_dict())
    save('issues.json', records)
    response_data = issue.to_dict()
    response_data['message'] = issue.describe()
    return respond(response_data, 201)
