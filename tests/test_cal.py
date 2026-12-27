import contextlib
import io
import sys
from types import SimpleNamespace
sys.path.insert(0,'.')
sys.path.insert(1,'..')
from datetime import date
import vobject
from calendar_cli import legacy
from calendar_cli.template import Template

"""calendar-cli is a command line utility, and it's an explicit design
goal that it should contain minimal logic except for parsing and
passing command line options and parameters to the caldav library and
printing output from the caldav library.  Functional tests verifying
that the tool actually works as intended is done through shell
scripts, and can be run through test_calendar-cli.sh.  There is no
goal to get complete code coverage through this unit test, though any
"extra" logic except for simple passing of options and parameters to
the caldav library ought to be tested here.  """

class TestTemplate:
    def setup_method(self):
        self.date = date(1990, 10, 10)

    def test_formatting_with_timespec(self):
        template=Template("This is an ISO date: {date:%F}")
        text = template.format(date=self.date)
        assert text == "This is an ISO date: 1990-10-10"

        text = template.format(foo=self.date)
        assert text == "This is an ISO date: "

    def test_formatting_with_simple_default(self):
        template=Template("This is an ISO date: {date:?(date is missing)?%F}")
        text = template.format(date=self.date)
        assert text == "This is an ISO date: 1990-10-10"

        text = template.format(foo=self.date)
        assert text == "This is an ISO date: (date is missing)"

    def test_subvalue_with_default(self):
        template = Template("This is a year: {date.year:?NA?>5}")
        text = template.format(date=self.date)
        assert text == "This is a year:  1990"
        text = template.format(foo=self.date)
        assert text == "This is a year:    NA"

    def test_missing_replaced_with_advanced_default(self):
        template = Template("Date is maybe {date:?{foo}?%F}")
        text = template.format(date=self.date)
        assert text == "Date is maybe 1990-10-10"
        text = template.format(foo=self.date)
        assert text == "Date is maybe 1990-10-10"
        text = template.format(foo=self.date, date=self.date)
        assert text == "Date is maybe 1990-10-10"

    def test_missing_replaced_with_even_more_advanced_default(self):
        template = Template("Date is maybe {date:?{foo:?bar?}?%F}")
        text = template.format(date=self.date)
        assert text == "Date is maybe 1990-10-10"
        text = template.format(foo=self.date)
        assert text == "Date is maybe 1990-10-10"
        text = template.format(foo=self.date, date=self.date)
        assert text == "Date is maybe 1990-10-10"
        text = template.format()
        assert text == "Date is maybe bar"


class _FakeTask:
    def __init__(self, data):
        self.data = data
        self._instance = None

    @property
    def instance(self):
        if self._instance is None:
            self._instance = vobject.readOne(self.data)
        return self._instance

    def save(self):
        self.data = self._instance.serialize()
        self._instance = None


class _FakeCalendar:
    def __init__(self, tasks=None):
        self.tasks = list(tasks or [])

    def add_event(self, ics):
        self.tasks.append(_FakeTask(ics))

    def todos(self, **kwargs):
        return list(self.tasks)

    def todo_by_uid(self, uid):
        for task in self.tasks:
            if task.instance.vtodo.uid.value == uid:
                return task
        raise KeyError(uid)


def _make_todo_args(**overrides):
    defaults = dict(
        icalendar=False,
        nocaldav=False,
        language="EN",
        timezone="UTC",
        todo_uid=None,
        is_child=False,
        alarm=None,
        set_dtstart=None,
        set_due=None,
        summaryline=["test task"],
        top=0,
        limit=0,
        offset=0,
        offsetn=0,
        overdue=False,
        hide_future=False,
        hide_parents=False,
        hide_children=False,
        list_categories=False,
        pdb=False,
        todo_template="{summary}",
        default_due=14,
        timestamp_format="%Y-%m-%d",
    )
    for attr in legacy.vtodo_txt_one + legacy.vtodo_txt_many:
        defaults[attr] = None
        defaults["no" + attr] = False
        defaults["set_" + attr] = None
    for attr in legacy.vtodo_txt_many:
        defaults["add_" + attr] = None
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _list_categories():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        legacy.todo_list(None, _make_todo_args(list_categories=True))
    return buf.getvalue().splitlines()


class TestCategories:
    def test_todo_add_strips_and_deduplicates_categories(self, monkeypatch):
        cal = _FakeCalendar()
        monkeypatch.setattr(legacy, "find_calendar", lambda conn, args: cal)

        legacy.todo_add(None, _make_todo_args(todo_uid="u1", set_categories="foo, bar, foo, "))

        assert _list_categories() == ["bar", "foo"]
        assert [t.instance.vtodo.uid.value for t in legacy.todo_select(None, _make_todo_args(categories="bar"))] == ["u1"]
        assert cal.tasks[0].instance.vtodo.categories.value == ["foo", "bar"]

    def test_todo_add_skips_blank_categories(self, monkeypatch):
        cal = _FakeCalendar()
        monkeypatch.setattr(legacy, "find_calendar", lambda conn, args: cal)

        legacy.todo_add(None, _make_todo_args(todo_uid="u1", set_categories=" , "))

        assert _list_categories() == []
        assert not hasattr(cal.tasks[0].instance.vtodo, "categories")

    def test_todo_edit_set_categories_splits_and_replaces_all_lines(self, monkeypatch):
        multi = _FakeTask(
            "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VTODO\r\nUID:u1\r\n"
            "SUMMARY:multi\r\nCATEGORIES:old1\r\nCATEGORIES:old2\r\n"
            "END:VTODO\r\nEND:VCALENDAR\r\n"
        )
        empty = _FakeTask(
            "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VTODO\r\nUID:u2\r\n"
            "SUMMARY:empty\r\nEND:VTODO\r\nEND:VCALENDAR\r\n"
        )
        cal = _FakeCalendar([multi, empty])
        monkeypatch.setattr(legacy, "find_calendar", lambda conn, args: cal)

        legacy.todo_edit(None, _make_todo_args(todo_uid="u1", set_categories="home, garden, home"))
        legacy.todo_edit(None, _make_todo_args(todo_uid="u2", set_categories="work,urgent"))

        assert _list_categories() == ["garden", "home", "urgent", "work"]
        assert [t.instance.vtodo.uid.value for t in legacy.todo_select(None, _make_todo_args(categories="home"))] == ["u1"]
        assert [t.instance.vtodo.uid.value for t in legacy.todo_select(None, _make_todo_args(categories="garden"))] == ["u1"]
        assert [t.instance.vtodo.uid.value for t in legacy.todo_select(None, _make_todo_args(categories="urgent"))] == ["u2"]
        assert len(cal.tasks[0].instance.vtodo.contents["categories"]) == 1

    def test_todo_edit_set_blank_categories_clears_property(self, monkeypatch):
        task = _FakeTask(
            "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VTODO\r\nUID:u1\r\n"
            "SUMMARY:clear\r\nCATEGORIES:one,two\r\nEND:VTODO\r\nEND:VCALENDAR\r\n"
        )
        cal = _FakeCalendar([task])
        monkeypatch.setattr(legacy, "find_calendar", lambda conn, args: cal)

        legacy.todo_edit(None, _make_todo_args(todo_uid="u1", set_categories=" , "))

        assert _list_categories() == []
        assert [t.instance.vtodo.uid.value for t in legacy.todo_select(None, _make_todo_args(nocategories=True))] == ["u1"]

    def test_todo_edit_add_categories_splits_and_deduplicates(self, monkeypatch):
        cal = _FakeCalendar()
        monkeypatch.setattr(legacy, "find_calendar", lambda conn, args: cal)

        legacy.todo_add(None, _make_todo_args(todo_uid="u1", set_categories="alpha"))
        legacy.todo_edit(None, _make_todo_args(todo_uid="u1", add_categories="alpha, beta, gamma"))

        assert _list_categories() == ["alpha", "beta", "gamma"]
        assert cal.tasks[0].instance.vtodo.categories.value == ["alpha", "beta", "gamma"]
        assert [t.instance.vtodo.uid.value for t in legacy.todo_select(None, _make_todo_args(categories="beta"))] == ["u1"]
        assert [t.instance.vtodo.uid.value for t in legacy.todo_select(None, _make_todo_args(categories="gamma"))] == ["u1"]

    def test_multiple_categories_lines_listed_and_selectable(self, monkeypatch):
        task = _FakeTask(
            "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VTODO\r\nUID:u1\r\n"
            "SUMMARY:multi\r\nCATEGORIES:one,two\r\nCATEGORIES:one,three\r\n"
            "END:VTODO\r\nEND:VCALENDAR\r\n"
        )
        cal = _FakeCalendar([task])
        monkeypatch.setattr(legacy, "find_calendar", lambda conn, args: cal)

        assert _list_categories() == ["one", "three", "two"]
        assert [t.instance.vtodo.uid.value for t in legacy.todo_select(None, _make_todo_args(categories="three"))] == ["u1"]

        legacy.todo_edit(None, _make_todo_args(todo_uid="u1", add_categories="three, four"))

        assert _list_categories() == ["four", "one", "three", "two"]
        assert cal.tasks[0].instance.vtodo.categories.value == ["one", "two", "three", "four"]

    def test_blank_categories_lines_match_nocategories(self, monkeypatch):
        blank = _FakeTask(
            "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VTODO\r\nUID:u1\r\n"
            "SUMMARY:blank\r\nCATEGORIES:\r\nEND:VTODO\r\nEND:VCALENDAR\r\n"
        )
        whitespace = _FakeTask(
            "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VTODO\r\nUID:u2\r\n"
            "SUMMARY:whitespace\r\nCATEGORIES:   \r\nEND:VTODO\r\nEND:VCALENDAR\r\n"
        )
        cal = _FakeCalendar([blank, whitespace])
        monkeypatch.setattr(legacy, "find_calendar", lambda conn, args: cal)

        assert _list_categories() == []
        assert [t.instance.vtodo.uid.value for t in legacy.todo_select(None, _make_todo_args(nocategories=True))] == ["u1", "u2"]

    def test_escaped_comma_in_rfc5545_category_preserved(self, monkeypatch):
        task = _FakeTask(
            "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VTODO\r\nUID:u1\r\n"
            "SUMMARY:escaped\r\nCATEGORIES:Sales\\, Q1,finance\r\n"
            "END:VTODO\r\nEND:VCALENDAR\r\n"
        )
        cal = _FakeCalendar([task])
        monkeypatch.setattr(legacy, "find_calendar", lambda conn, args: cal)

        assert set(_list_categories()) == {"Sales, Q1", "finance"}
        assert [t.instance.vtodo.uid.value for t in legacy.todo_select(None, _make_todo_args(categories="Sales, Q1"))] == ["u1"]
