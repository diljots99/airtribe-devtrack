"""DevTrack's data model as plain Python classes (no Django ORM: data lives in JSON files)."""
from abc import ABC, abstractmethod
from datetime import datetime

STATUSES = ('open', 'in_progress', 'resolved', 'closed')
PRIORITIES = ('low', 'medium', 'high', 'critical')


def _is_id(value):
    # bool is a subclass of int, so rule it out explicitly.
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _is_blank(value):
    return not isinstance(value, str) or not value.strip()


class BaseEntity(ABC):
    @abstractmethod
    def validate(self):
        pass

    def to_dict(self):
        return {key: value for key, value in self.__dict__.items()}


class Reporter(BaseEntity):
    def __init__(self, id, name, email, team):
        self.id = id
        self.name = name
        self.email = email
        self.team = team

    def validate(self):
        if not _is_id(self.id):
            raise ValueError('id must be a positive integer')
        if _is_blank(self.name):
            raise ValueError('Name cannot be empty')
        if not isinstance(self.email, str) or '@' not in self.email:
            raise ValueError('Invalid email')
        if _is_blank(self.team):
            raise ValueError('Team cannot be empty')


class Issue(BaseEntity):
    def __init__(self, id, title, description, status, priority, reporter_id, created_at=None):
        self.id = id
        self.title = title
        self.description = description
        self.status = status
        self.priority = priority
        self.reporter_id = reporter_id
        self.created_at = created_at or str(datetime.now())

    def validate(self):
        if not _is_id(self.id):
            raise ValueError('id must be a positive integer')
        if _is_blank(self.title):
            raise ValueError('Title cannot be empty')
        if not isinstance(self.description, str):
            raise ValueError('Description must be text')
        if self.status not in STATUSES:
            raise ValueError(f"Status must be one of: {', '.join(STATUSES)}")
        if self.priority not in PRIORITIES:
            raise ValueError(f"Priority must be one of: {', '.join(PRIORITIES)}")
        if not _is_id(self.reporter_id):
            raise ValueError('reporter_id must be a positive integer')

    def describe(self):
        return f"{self.title} [{self.priority}]"


class CriticalIssue(Issue):
    def describe(self):
        return f"[URGENT] {self.title} — needs immediate attention"


class LowPriorityIssue(Issue):
    def describe(self):
        return f"{self.title} — low priority, handle when free"
