"""Tests for calendar_cli.legacy."""
from types import SimpleNamespace

import caldav
import pytest
from icalendar import Calendar

from calendar_cli.legacy import todo_complete

TASK = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//calendar-cli//tests//EN
BEGIN:VTODO
UID:recurring-task
DTSTAMP:20260101T120000Z
DTSTART:20260101T120000Z
SUMMARY:Recurring task
RRULE:{}
STATUS:NEEDS-ACTION
END:VTODO
END:VCALENDAR
"""


@pytest.mark.parametrize(
    ("rrule", "remaining_rrule"),
    [
        ("FREQ=DAILY", "FREQ=DAILY"),
        ("FREQ=DAILY;COUNT=3", "FREQ=DAILY;COUNT=2"),
        ("FREQ=DAILY;COUNT=1", None),
    ],
)
def test_todo_complete_recurring(monkeypatch, rrule, remaining_rrule):
    calendar = caldav.Calendar(url="https://calendar.example/tasks/")
    task = caldav.Todo(data=TASK.format(rrule), parent=calendar)
    saved = {}

    def save(self, *args, **kwargs):
        todo = Calendar.from_ical(self.data).walk("VTODO")[0]
        saved[str(todo["UID"])] = todo

    monkeypatch.setattr(caldav.Todo, "save", save)
    monkeypatch.setattr("calendar_cli.legacy.todo_select", lambda *args: [task])
    todo_complete(None, SimpleNamespace(nocaldav=False))

    original = saved.pop("recurring-task")
    if remaining_rrule is None:
        assert original["STATUS"] == "COMPLETED"
        assert not saved
    else:
        assert original["STATUS"] == "NEEDS-ACTION"
        assert original["RRULE"].to_ical().decode() == remaining_rrule
        (completed,) = saved.values()
        assert completed["STATUS"] == "COMPLETED"
        assert "RRULE" not in completed
