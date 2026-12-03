import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, override_settings

from issues.models import BaseEntity, CriticalIssue, Issue, LowPriorityIssue, Reporter

PROJECT_DIR = Path(settings.BASE_DIR)


def make_issue(cls=Issue, **overrides):
    fields = dict(id=1, title='Login broken', description='iOS 17', status='open',
                  priority='medium', reporter_id=1)
    fields.update(overrides)
    return cls(**fields)


class PartAModelTests(SimpleTestCase):
    """Part A: BaseEntity, validate() and to_dict()."""

    def test_base_entity_is_abstract(self):
        with self.assertRaises(TypeError):
            BaseEntity()

    def test_both_entities_inherit_base_entity(self):
        self.assertTrue(issubclass(Reporter, BaseEntity))
        self.assertTrue(issubclass(Issue, BaseEntity))

    def test_reporter_to_dict(self):
        r = Reporter(1, 'Asha Rao', 'asha@example.com', 'backend')
        self.assertEqual(r.to_dict(), {'id': 1, 'name': 'Asha Rao',
                                       'email': 'asha@example.com', 'team': 'backend'})

    def test_reporter_validation(self):
        Reporter(1, 'Asha', 'asha@example.com', 'backend').validate()
        cases = [
            (Reporter(1, '', 'a@b.com', 'backend'), 'Name cannot be empty'),
            (Reporter(1, 'Asha', 'not-an-email', 'backend'), 'Invalid email'),
            (Reporter(1, 'Asha', 'a@b.com', ''), 'Team cannot be empty'),
            (Reporter(1, '   ', 'a@b.com', 'backend'), 'Name cannot be empty'),
            (Reporter('1', 'Asha', 'a@b.com', 'backend'), 'id must be a positive integer'),
            (Reporter(0, 'Asha', 'a@b.com', 'backend'), 'id must be a positive integer'),
        ]
        for reporter, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesMessage(ValueError, message):
                    reporter.validate()

    def test_issue_validation(self):
        make_issue().validate()
        cases = [
            (make_issue(title=''), 'Title cannot be empty'),
            (make_issue(title='   '), 'Title cannot be empty'),
            (make_issue(title=123), 'Title cannot be empty'),
            (make_issue(description=None), 'Description must be text'),
            (make_issue(status='done'), 'Status must be one of'),
            (make_issue(priority='urgent'), 'Priority must be one of'),
            (make_issue(reporter_id='1'), 'reporter_id must be a positive integer'),
            (make_issue(id=True), 'id must be a positive integer'),
            (make_issue(id=-3), 'id must be a positive integer'),
        ]
        for issue, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesMessage(ValueError, message):
                    issue.validate()

    def test_issue_to_dict_has_every_field_and_created_at(self):
        d = make_issue().to_dict()
        self.assertEqual(set(d), {'id', 'title', 'description', 'status', 'priority',
                                  'reporter_id', 'created_at'})
        self.assertTrue(d['created_at'])


class PartBSubclassTests(SimpleTestCase):
    """Part B: subclasses override describe()."""

    def test_describe_per_class(self):
        self.assertEqual(make_issue(priority='medium').describe(), 'Login broken [medium]')
        self.assertEqual(make_issue(CriticalIssue, priority='critical').describe(),
                         '[URGENT] Login broken — needs immediate attention')
        self.assertEqual(make_issue(LowPriorityIssue, priority='low').describe(),
                         'Login broken — low priority, handle when free')

    def test_subclasses_inherit_issue(self):
        self.assertTrue(issubclass(CriticalIssue, Issue))
        self.assertTrue(issubclass(LowPriorityIssue, Issue))


class ApiTestCase(SimpleTestCase):
    """Each test gets its own empty data folder."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data_dir = Path(tmp.name)
        override = override_settings(DATA_DIR=self.data_dir)
        override.enable()
        self.addCleanup(override.disable)

    def post(self, url, body):
        return self.client.post(url, json.dumps(body), content_type='application/json')

    def add_reporter(self, **overrides):
        body = dict(id=1, name='Asha Rao', email='asha@example.com', team='backend')
        body.update(overrides)
        return self.post('/api/reporters/', body)

    def add_issue(self, **overrides):
        body = dict(id=1, title='Login button not working on mobile',
                    description='Users on iOS 17 cannot tap the login button',
                    status='open', priority='critical', reporter_id=1)
        body.update(overrides)
        return self.post('/api/issues/', body)

    def stored(self, filename):
        return json.loads((self.data_dir / filename).read_text())


class ReporterEndpointTests(ApiTestCase):

    def test_create_reporter_returns_201_and_saves_to_json(self):
        res = self.add_reporter()
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()['email'], 'asha@example.com')
        self.assertEqual(self.stored('reporters.json'), [res.json()])

    def test_create_reporter_validation_returns_400(self):
        res = self.add_reporter(email='nope')
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json(), {'error': 'Invalid email'})

    def test_create_reporter_rejects_bad_bodies(self):
        self.assertEqual(self.client.post('/api/reporters/', 'not json',
                                          content_type='application/json').status_code, 400)
        res = self.post('/api/reporters/', {'name': 'Asha'})
        self.assertEqual(res.status_code, 400)
        self.assertIn('Missing field(s): email, team', res.json()['error'])

    def test_duplicate_reporter_id_returns_400(self):
        self.add_reporter()
        res = self.add_reporter()
        self.assertEqual(res.status_code, 400)
        self.assertEqual(len(self.stored('reporters.json')), 1)

    def test_id_is_assigned_when_missing(self):
        self.add_reporter()
        body = dict(name='Ben', email='ben@example.com', team='devops')
        self.assertEqual(self.post('/api/reporters/', body).json()['id'], 2)

    def test_get_all_reporters(self):
        self.assertEqual(self.client.get('/api/reporters/').json(), [])
        self.add_reporter()
        self.add_reporter(id=2, name='Ben')
        self.assertEqual(len(self.client.get('/api/reporters/').json()), 2)

    def test_get_reporter_by_id(self):
        self.add_reporter()
        res = self.client.get('/api/reporters/?id=1')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['name'], 'Asha Rao')

    def test_get_missing_reporter_returns_404(self):
        res = self.client.get('/api/reporters/?id=99')
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.json(), {'error': 'Reporter not found'})

    def test_non_integer_id_returns_400(self):
        self.assertEqual(self.client.get('/api/reporters/?id=abc').status_code, 400)

    def test_other_methods_return_405(self):
        self.assertEqual(self.client.delete('/api/reporters/').status_code, 405)


class IssueEndpointTests(ApiTestCase):

    def setUp(self):
        super().setUp()
        self.add_reporter()

    def test_brief_sample_request_returns_expected_response(self):
        res = self.add_issue()
        self.assertEqual(res.status_code, 201)
        body = res.json()
        expected = {
            'id': 1,
            'title': 'Login button not working on mobile',
            'description': 'Users on iOS 17 cannot tap the login button',
            'status': 'open',
            'priority': 'critical',
            'reporter_id': 1,
            'message': '[URGENT] Login button not working on mobile — needs immediate attention',
        }
        self.assertEqual({k: body[k] for k in expected}, expected)
        self.assertIn('created_at', body)

    def test_message_depends_on_priority(self):
        self.assertTrue(self.add_issue(id=2, priority='low').json()['message']
                        .endswith('low priority, handle when free'))
        self.assertTrue(self.add_issue(id=3, priority='high').json()['message']
                        .endswith('[high]'))
        self.assertTrue(self.add_issue(id=4, priority='medium').json()['message']
                        .endswith('[medium]'))

    def test_issue_is_saved_without_message(self):
        self.add_issue()
        stored = self.stored('issues.json')
        self.assertEqual(len(stored), 1)
        self.assertNotIn('message', stored[0])

    def test_empty_title_returns_400_with_brief_message(self):
        res = self.add_issue(title='')
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json(), {'error': 'Title cannot be empty'})

    def test_bad_status_or_priority_returns_400(self):
        self.assertEqual(self.add_issue(status='done').status_code, 400)
        self.assertEqual(self.add_issue(priority='urgent').status_code, 400)

    def test_unknown_reporter_returns_400(self):
        res = self.add_issue(reporter_id=42)
        self.assertEqual(res.status_code, 400)
        self.assertFalse((self.data_dir / 'issues.json').exists())

    def test_duplicate_issue_id_returns_400(self):
        self.add_issue()
        self.assertEqual(self.add_issue().status_code, 400)

    def test_get_all_issues(self):
        self.add_issue()
        self.add_issue(id=2, priority='low')
        self.assertEqual(len(self.client.get('/api/issues/').json()), 2)

    def test_get_issue_by_id(self):
        self.add_issue()
        res = self.client.get('/api/issues/?id=1')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['title'], 'Login button not working on mobile')

    def test_get_missing_issue_returns_404_with_brief_message(self):
        res = self.client.get('/api/issues/?id=99')
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.json(), {'error': 'Issue not found'})

    def test_filter_by_status(self):
        self.add_issue(id=1, status='open')
        self.add_issue(id=2, status='closed')
        self.add_issue(id=3, status='open')
        res = self.client.get('/api/issues/?status=open')
        self.assertEqual([i['id'] for i in res.json()], [1, 3])
        self.assertEqual(self.client.get('/api/issues/?status=resolved').json(), [])

    def test_trailing_slash_is_optional(self):
        res = self.client.post('/api/issues', json.dumps(dict(
            title='No slash', description='', status='open', priority='high', reporter_id=1)),
            content_type='application/json')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(self.client.get('/api/reporters').status_code, 200)

    def test_response_keeps_non_ascii_readable(self):
        res = self.add_issue()
        self.assertIn('— needs immediate attention', res.content.decode('utf-8'))
        self.add_issue(id=2, title='लॉगिन बटन')
        self.assertIn('लॉगिन बटन', (self.data_dir / 'issues.json').read_text(encoding='utf-8'))

    def test_filter_by_unknown_status_returns_400(self):
        self.assertEqual(self.client.get('/api/issues/?status=done').status_code, 400)


class ProjectSetupTests(SimpleTestCase):

    def test_issues_app_is_registered(self):
        self.assertIn('issues', settings.INSTALLED_APPS)

    def test_settings_fail_closed_without_secret_key(self):
        env = {k: v for k, v in os.environ.items()
               if k not in ('DJANGO_DEBUG', 'DJANGO_SECRET_KEY')}
        env['DJANGO_SETTINGS_MODULE'] = 'devtrack.settings'
        result = subprocess.run(
            [sys.executable, '-c', 'import django; django.setup()'],
            cwd=PROJECT_DIR, env=env, capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('ImproperlyConfigured', result.stderr)
