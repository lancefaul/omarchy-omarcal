"""When an event's alarms fall due, and what is done about it.

Every event here is invented. Nothing reaches a network: the alerts engine
reads the cache and its own table, which is the whole point of it living in
the helper rather than in the shell.
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
HELPER = os.path.join(HERE, "..", "..", "helper", "omarcal-helper")
_loader = importlib.machinery.SourceFileLoader("omarcal_helper_alerts", HELPER)
_spec = importlib.util.spec_from_loader("omarcal_helper_alerts", _loader)
helper = importlib.util.module_from_spec(_spec)
_loader.exec_module(helper)

CAL = "https://example.invalid/home/cal/"
OTHER = "https://example.invalid/home/other/"


def ics(uid, start, alarms=("-PT15M",), rrule="", summary="Lunch",
        action="DISPLAY", extra=(), duration=3600):
    """One VEVENT, with an alarm for each trigger given."""
    end = start + timedelta(seconds=duration)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//omarcal//tests//EN", "BEGIN:VEVENT",
             f"UID:{uid}", "DTSTAMP:20260101T000000Z",
             f"DTSTART;TZID=America/Chicago:{start.strftime('%Y%m%dT%H%M%S')}",
             f"DTEND;TZID=America/Chicago:{end.strftime('%Y%m%dT%H%M%S')}",
             f"SUMMARY:{summary}"]
    if rrule:
        lines.append("RRULE:" + rrule)
    lines += list(extra)
    for trigger in alarms:
        lines += ["BEGIN:VALARM", f"ACTION:{action}", "DESCRIPTION:Reminder",
                  f"TRIGGER:{trigger}", "END:VALARM"]
    lines += ["END:VEVENT", "END:VCALENDAR", ""]
    return "\r\n".join(lines)


class Alerts(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.conn = helper.sqlite3.connect(os.path.join(self.dir.name, "c.db"))
        self.conn.executescript(helper.SCHEMA)
        # `pending` arrives by migration rather than in the schema itself.
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(objects)")}
        if "pending" not in cols:
            self.conn.execute("ALTER TABLE objects ADD COLUMN pending INTEGER NOT NULL DEFAULT 0")
        self.conn.execute("INSERT INTO accounts(user, server) VALUES('me@example.com', ?)",
                          (helper.ICLOUD,))
        for url, name in ((CAL, "Cal"), (OTHER, "Other")):
            self.conn.execute("INSERT INTO calendars(url, name, enabled, account)"
                              " VALUES(?, ?, 1, 'me@example.com')", (url, name))
        # A round local moment to count from: Thursday 24 September, 2pm.
        self.now = datetime(2026, 9, 24, 14, 0, 0, tzinfo=helper.LOCAL_TZ)
        self.seconds = int(self.now.timestamp())
        self.since(self.seconds - 86400)

    def tearDown(self):
        self.conn.close()
        self.dir.cleanup()

    def since(self, when):
        self.conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES('alertsSince', ?)",
                          (json.dumps(int(when)),))

    def store(self, text, calendar=CAL, uid="e1"):
        helper.put_row(self.conn, calendar + uid + ".ics", text, '"e"', 0)

    def due(self, at=0):
        return helper.alerts_due(self.conn, at or self.seconds)

    def at(self, minutes):
        """A local time, so many minutes from `now`."""
        return (self.now + timedelta(minutes=minutes)).replace(tzinfo=None)

    # ------------------------------------------------------------ when it falls

    def test_an_alarm_falls_due_its_own_lead_before_the_event(self):
        # 2:15pm event, fifteen minutes' warning: due exactly now.
        self.store(ics("e1", self.at(30), alarms=("-PT15M",)))
        answer = self.due()
        self.assertEqual([a["title"] for a in answer["raise"]], [])
        self.store(ics("e2", self.at(15), alarms=("-PT15M",)), uid="e2")
        answer = self.due()
        self.assertEqual([a["title"] for a in answer["raise"]], ["Lunch"])
        self.assertEqual(answer["alerts"][0]["start"][11:16], "14:15")

    def test_the_next_one_is_reported_so_the_panel_can_sleep_until_then(self):
        self.store(ics("e1", self.at(90), alarms=("-PT15M",)))
        self.store(ics("e2", self.at(300), alarms=("-PT15M",)), uid="e2")
        # 1:15 away, not 4:45: the soonest of them.
        self.assertEqual(self.due()["nextAt"], self.seconds + 75 * 60)

    def test_an_alarm_can_hang_off_the_end_of_an_event(self):
        self.store(ics("e1", self.at(-70), duration=3600,
                       extra=(), alarms=()) .replace(
            "END:VEVENT",
            "BEGIN:VALARM\r\nACTION:DISPLAY\r\nDESCRIPTION:Reminder\r\n"
            "TRIGGER;RELATED=END:PT10M\r\nEND:VALARM\r\nEND:VEVENT"))
        # Ended at 1:50pm, ten minutes after that is 2pm: now.
        self.assertEqual([a["title"] for a in self.due()["raise"]], ["Lunch"])

    def test_an_alarm_written_as_an_instant_fires_at_that_instant(self):
        stamp = self.now.astimezone(helper.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.store(ics("e1", self.at(600), alarms=(),).replace(
            "END:VEVENT",
            "BEGIN:VALARM\r\nACTION:DISPLAY\r\nDESCRIPTION:Reminder\r\n"
            f"TRIGGER;VALUE=DATE-TIME:{stamp}\r\nEND:VALARM\r\nEND:VEVENT"))
        self.assertEqual(len(self.due()["raise"]), 1, "fires on its own time, not the event's")

    def test_every_occurrence_of_a_series_gets_its_own_alarm(self):
        # Daily at 2:15pm with a 15 minute warning: today's is due now, and
        # tomorrow's is what the panel should wait for.
        self.store(ics("e1", self.at(15), alarms=("-PT15M",), rrule="FREQ=DAILY;COUNT=5"))
        answer = self.due()
        self.assertEqual(len(answer["raise"]), 1, "only the one whose time has come")
        self.assertEqual(answer["nextAt"], self.seconds + 24 * 60 * 60)

    def test_an_alarm_a_week_ahead_is_still_found(self):
        # A week's warning of an event a week today: due now, and only found
        # if the search looks that far past the window it is asked about.
        self.store(ics("e1", self.at(7 * 24 * 60), alarms=("-P1W",)))
        self.assertEqual(len(self.due()["raise"]), 1)

    def test_an_email_alarm_is_the_servers_to_send_not_ours(self):
        self.store(ics("e1", self.at(15), action="EMAIL"))
        answer = self.due()
        self.assertEqual(answer["raise"], [])
        self.assertEqual(answer["alerts"], [])

    def test_a_hidden_calendar_says_nothing(self):
        self.store(ics("e1", self.at(15)), calendar=OTHER)
        self.conn.execute("UPDATE calendars SET enabled=0 WHERE url=?", (OTHER,))
        self.assertEqual(self.due()["raise"], [])

    # ------------------------------------------------------- all-day events

    def in_zone(self, name):
        saved = helper.LOCAL_TZ
        helper.LOCAL_TZ = ZoneInfo(name)
        self.addCleanup(setattr, helper, "LOCAL_TZ", saved)
        self.since(0)

    def all_day(self, date, trigger, extra=()):
        day = datetime.strptime(date, "%Y%m%d")
        text = ics("e1", day, alarms=(trigger,), extra=extra, duration=86400)
        return re.sub(r"DT(START|END);TZID=America/Chicago:(\d{8})T000000",
                      r"DT\1;VALUE=DATE:\2", text)

    def test_an_all_day_alarm_counts_from_local_midnight(self):
        # 9am on the day is 9am where the person is, in and out of DST.
        for zone in ("America/Chicago", "Asia/Tokyo", "UTC"):
            for date in ("20260924", "20261224", "20270314"):
                with self.subTest(zone=zone, date=date):
                    self.in_zone(zone)
                    self.conn.execute("DELETE FROM objects")
                    self.conn.execute("DELETE FROM alerts")
                    self.store(self.all_day(date, "PT9H"))
                    nine = int(datetime.strptime(date + "09", "%Y%m%d%H")
                               .replace(tzinfo=ZoneInfo(zone)).timestamp())
                    self.assertEqual(self.due(nine - 60)["raise"], [])
                    raised = self.due(nine)["raise"]
                    self.assertEqual(len(raised), 1)
                    self.assertEqual(raised[0]["start"], f"{date[:4]}-{date[4:6]}-{date[6:]}")

    def test_an_edited_all_day_occurrence_counts_from_local_midnight_too(self):
        self.in_zone("America/Chicago")
        series = self.all_day("20260922", "PT9H", extra=("RRULE:FREQ=DAILY;COUNT=2",))
        edited = self.all_day("20260924", "PT9H",
                              extra=("RECURRENCE-ID;VALUE=DATE:20260923",))
        event = edited[edited.index("BEGIN:VEVENT"):edited.index("END:VCALENDAR")]
        self.store(series.replace("END:VCALENDAR", event + "END:VCALENDAR"))
        nine = int(datetime(2026, 9, 24, 9, tzinfo=ZoneInfo("America/Chicago")).timestamp())
        self.assertEqual(self.due(nine - 60)["raise"], [])
        self.assertEqual(len(self.due(nine)["raise"]), 1)

    # ------------------------------------------- what other people can send

    def test_an_absurd_lead_does_not_silence_everything_else(self):
        for uid, trigger in (("bad1", "-P800000D"), ("bad2", "P99999999999999D")):
            self.store(ics(uid, self.at(600), alarms=(trigger,)), uid=uid)
        self.store(ics("e1", self.at(15)))
        self.assertEqual([a["uid"] for a in self.due()["raise"]], ["e1"])

    def test_one_object_that_fails_is_skipped(self):
        self.store(ics("bad", self.at(15)), uid="bad")
        self.store(ics("e1", self.at(15)))
        real = helper.alarm_plans

        def plans(comp):
            if comp.get_uid() == "bad":
                raise RuntimeError("unreadable")
            return real(comp)

        with mock.patch.object(helper, "alarm_plans", plans), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual([a["uid"] for a in self.due()["raise"]], ["e1"])

    def test_the_same_event_in_two_calendars_is_said_once(self):
        self.store(ics("e1", self.at(15)))
        self.store(ics("e1", self.at(15)), calendar=OTHER)
        answer = self.due()
        self.assertEqual((len(answer["raise"]), len(answer["alerts"])), (1, 1))

    def test_one_event_pops_once_however_many_alarms_it_has(self):
        # Sixty of them, more than the list holds, and all later than mine.
        self.store(ics("e1", self.at(10), summary="Mine"))
        self.store(ics("bad", self.at(15), alarms=[f"-PT{15 * 60 + n}S" for n in range(60)]),
                   uid="bad")
        self.assertEqual([a["uid"] for a in self.due()["raise"]], ["e1", "bad"])

    def test_more_events_than_fit_on_screen_are_listed(self):
        many = helper.ALERT_POP_LIMIT + 3
        for n in range(many):
            self.store(ics(f"e{n}", self.at(15)), uid=f"e{n}")
        answer = self.due()
        self.assertEqual(len(answer["raise"]), helper.ALERT_POP_LIMIT)
        self.assertEqual(len(answer["alerts"]), many)
        self.assertEqual(sum(a["popped"] for a in answer["alerts"]), helper.ALERT_POP_LIMIT)

    def test_they_are_raised_in_the_order_they_fell_due(self):
        self.store(ics("late", self.at(15)), uid="late")
        self.store(ics("early", self.at(5)), uid="early")
        self.assertEqual([a["uid"] for a in self.due()["raise"]], ["early", "late"])

    def test_a_start_no_clock_can_show_is_skipped(self):
        # The last second of 9999 in UTC is the year 10000 east of it.
        self.in_zone("Asia/Tokyo")
        at = self.now.astimezone(helper.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.store("\r\n".join([
            "BEGIN:VCALENDAR", "VERSION:2.0", "BEGIN:VEVENT", "UID:bad", "SUMMARY:Bad",
            "DTSTART:99991231T235959Z", f"RECURRENCE-ID:{at}", f"RDATE:{at}",
            "BEGIN:VALARM", "ACTION:DISPLAY", f"TRIGGER;VALUE=DATE-TIME:{at}", "END:VALARM",
            "END:VEVENT", "END:VCALENDAR", ""]), uid="bad")
        self.store(ics("e1", self.at(15)))
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual([a["uid"] for a in self.due()["raise"]], ["e1"])

    def test_a_row_already_stored_with_such_a_start_is_skipped_too(self):
        self.in_zone("Asia/Tokyo")
        self.store(ics("e1", self.at(15)))
        self.due()
        self.conn.execute("INSERT INTO alerts SELECT 'bad', uid, rid, calendar, calendar_url,"
                          " title, at, 253402300799, 0, fired, popped, 0, 0 FROM alerts")
        self.assertEqual([a["uid"] for a in self.due()["alerts"]], ["e1"])

    def test_a_cancelled_event_says_nothing(self):
        self.store(ics("e1", self.at(15), extra=("STATUS:CANCELLED",)))
        self.assertEqual(self.due()["alerts"], [])

    def test_only_my_own_no_silences_an_invitation(self):
        no = "ATTENDEE;PARTSTAT=DECLINED:mailto:%s@example.com"
        self.store(ics("e1", self.at(15), extra=(no % "sam",)))
        self.store(ics("e2", self.at(15), extra=(no % "me",)), uid="e2")
        self.assertEqual([a["uid"] for a in self.due()["alerts"]], ["e1"])

    # --------------------------------------------------------------- recording

    def test_the_same_alarm_is_never_raised_twice(self):
        self.store(ics("e1", self.at(15)))
        self.assertEqual(len(self.due()["raise"]), 1)
        again = self.due(self.seconds + 60)
        self.assertEqual(again["raise"], [], "already recorded")
        self.assertEqual(len(again["alerts"]), 1, "and still in the list")

    def test_one_that_came_while_the_shell_was_down_is_listed_not_raised(self):
        self.store(ics("e1", self.at(-120)))   # due two hours and a quarter ago
        answer = self.due()
        self.assertEqual(answer["raise"], [], "too old to throw on screen")
        self.assertEqual(len(answer["alerts"]), 1, "but not lost")
        self.assertFalse(answer["alerts"][0]["popped"])

    def test_one_that_came_a_few_minutes_ago_still_reaches_the_desktop(self):
        self.store(ics("e1", self.at(10)))     # 2:10pm, warned at 1:55pm
        self.assertEqual(len(self.due()["raise"]), 1)

    def test_nothing_from_before_alerts_were_asked_for(self):
        self.since(self.seconds - 60)          # switched on a minute ago
        self.store(ics("e1", self.at(-30)))    # an alarm from half an hour ago
        self.assertEqual(self.due()["alerts"], [], "the past is not news")

    def test_the_first_ever_check_draws_its_own_line(self):
        self.conn.execute("DELETE FROM settings WHERE key='alertsSince'")
        self.store(ics("e1", self.at(-30)))
        self.assertEqual(self.due()["alerts"], [])
        stored = self.conn.execute(
            "SELECT value FROM settings WHERE key='alertsSince'").fetchone()
        self.assertEqual(json.loads(stored[0]), self.seconds)

    def test_a_reminder_moved_to_a_new_time_is_raised_again(self):
        self.store(ics("e1", self.at(15)))
        self.assertEqual(len(self.due()["raise"]), 1)
        # The event moves an hour later; its alarm has not happened yet.
        self.store(ics("e1", self.at(75)))
        self.assertEqual(self.due(self.seconds + 60 * 60)["raise"][0]["title"], "Lunch")

    def test_switched_off_it_records_nothing(self):
        self.store(ics("e0", self.at(10)), uid="e0")
        self.assertEqual(self.due()["unseen"], 1)
        self.conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES"
                          "('alertsEnabled', 'false')")
        self.store(ics("e1", self.at(15)))
        answer = self.due()
        self.assertFalse(answer["enabled"])
        self.assertEqual(answer["unseen"], 0)
        self.assertEqual(answer["alerts"], [])

    def test_old_rows_do_not_pile_up_for_ever(self):
        self.store(ics("e1", self.at(15)))
        self.due()
        later = self.seconds + (helper.ALERT_KEEP_DAYS + 1) * 86400
        self.assertEqual(self.due(later)["alerts"], [], "swept once it is a fortnight old")

    # ------------------------------------------------------------- the list

    def test_reading_the_list_clears_the_count(self):
        self.store(ics("e1", self.at(15)))
        self.assertEqual(self.due()["unseen"], 1)
        self.assertEqual(helper.alerts_seen(self.conn)["unseen"], 0)
        self.assertEqual(len(helper.alert_rows(self.conn)), 1, "read, not gone")

    def test_one_can_be_let_go_of_or_all_of_them(self):
        self.store(ics("e1", self.at(15)))
        self.store(ics("e2", self.at(10), summary="Call"), uid="e2")
        rows = self.due()["alerts"]
        self.assertEqual(len(rows), 2)
        left = helper.alerts_clear(self.conn, rows[0]["key"])["alerts"]
        self.assertEqual([r["title"] for r in left], [rows[1]["title"]])
        self.assertEqual(helper.alerts_clear(self.conn)["alerts"], [])

    def test_a_dismissed_alarm_does_not_come_back_on_the_next_check(self):
        self.store(ics("e1", self.at(15)))
        key = self.due()["alerts"][0]["key"]
        helper.alerts_clear(self.conn, key)
        self.assertEqual(self.due(self.seconds + 120)["alerts"], [])

    def test_the_list_says_which_calendar_it_came_from(self):
        self.store(ics("e1", self.at(15)), calendar=OTHER)
        row = self.due()["alerts"][0]
        self.assertEqual((row["calendar"], row["calendarUrl"]), ("Other", OTHER))

    # -------------------------------------------------------- reading durations

    def test_durations_are_read_the_way_calendars_write_them(self):
        self.assertEqual(helper.duration_seconds("-PT15M"), -900)
        self.assertEqual(helper.duration_seconds("PT9H"), 32400)
        self.assertEqual(helper.duration_seconds("-P1W"), -604800)
        self.assertEqual(helper.duration_seconds("-P1DT2H3M4S"), -(86400 + 7384))
        self.assertEqual(helper.duration_seconds("P0D"), 0)
        self.assertIsNone(helper.duration_seconds("15 minutes"))
        self.assertIsNone(helper.duration_seconds(""))


if __name__ == "__main__":
    unittest.main()
