"""Calendar data from other people is untrusted.

A shared calendar's owner or an invitation can carry an event that repeats
every second. Every event here is invented; nothing reaches a network.
"""
import importlib.machinery
import importlib.util
import os
import sys
import time
import unittest
from datetime import datetime, timedelta

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
HELPER = os.path.join(HERE, "..", "..", "helper", "omarcal-helper")
_loader = importlib.machinery.SourceFileLoader("omarcal_helper_untrusted", HELPER)
_spec = importlib.util.spec_from_loader("omarcal_helper_untrusted", _loader)
helper = importlib.util.module_from_spec(_spec)
_loader.exec_module(helper)

CAL = {"url": "https://example.invalid/home/cal/", "name": "Shared", "color": "#888888",
       "readonly": True, "account": "me@example.com"}


def ics(rrule, alarm=False):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//omarcal//tests//EN", "BEGIN:VEVENT",
             "UID:flood-1", "DTSTAMP:20260101T000000Z",
             "DTSTART:20261001T000000Z", "DTEND:20261001T000001Z",
             "SUMMARY:Flood", "RRULE:" + rrule]
    if alarm:
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Reminder",
                  "TRIGGER:-PT1M", "END:VALARM"]
    lines += ["END:VEVENT", "END:VCALENDAR", ""]
    return "\r\n".join(lines)


START = datetime(2026, 10, 1, tzinfo=helper.timezone.utc)
END = START + timedelta(days=31)


class Flood(unittest.TestCase):
    def test_a_secondly_event_stops_at_the_cap(self):
        out = []
        began = time.monotonic()
        helper.expand(ics("FREQ=SECONDLY"), CAL, START, END, out)
        self.assertLess(time.monotonic() - began, 2.0)
        self.assertEqual(len(out), helper.MAX_OCCURRENCES)
        self.assertTrue(all(item.get("capped") for item in out))

    def test_an_ordinary_event_is_not_marked(self):
        out = []
        helper.expand(ics("FREQ=DAILY"), CAL, START, END, out)
        self.assertEqual(len(out), 31)
        self.assertFalse(any(item.get("capped") for item in out))

    def test_time_of_day_lists_count_too(self):
        out = []
        hours = ",".join(str(h) for h in range(24))
        minutes = ",".join(str(m) for m in range(60))
        helper.expand(ics(f"FREQ=DAILY;BYHOUR={hours};BYMINUTE={minutes}"), CAL, START, END, out)
        self.assertEqual(len(out), helper.MAX_OCCURRENCES)
        self.assertTrue(out[0].get("capped"))

    def test_only_a_rule_that_could_flood_is_walked_in_steps(self):
        flood = helper.parse_ics(ics("FREQ=MINUTELY"))
        weekly = helper.parse_ics(ics("FREQ=WEEKLY;INTERVAL=1"))
        master = lambda parsed: helper.split_master_overrides(parsed, helper.vevents(parsed))[0]
        self.assertTrue(helper.could_flood(master(flood), 31))
        self.assertFalse(helper.could_flood(master(weekly), 31))

    def test_an_event_crossing_a_step_is_reported_once(self):
        long = ics("FREQ=SECONDLY;INTERVAL=7200").replace("DTEND:20261001T000001Z", "DTEND:20261001T013000Z")
        out = []
        real = helper.could_flood
        helper.could_flood = lambda *_: True
        try:
            helper.expand(long, CAL, START, START + timedelta(days=1), out)
        finally:
            helper.could_flood = real
        starts = [item["start"] for item in out]
        self.assertEqual(len(starts), len(set(starts)))
        self.assertEqual(len(starts), 12)

    def test_a_wide_interval_on_a_coarse_rule_still_counts(self):
        every_second = (";BYMONTHDAY=" + ",".join(str(d) for d in range(1, 32))
                        + ";BYHOUR=" + ",".join(str(h) for h in range(24))
                        + ";BYMINUTE=" + ",".join(str(m) for m in range(60))
                        + ";BYSECOND=" + ",".join(str(x) for x in range(60)))
        parsed = helper.parse_ics(ics("FREQ=YEARLY;INTERVAL=10000;BYMONTH=10" + every_second))
        master = helper.split_master_overrides(parsed, helper.vevents(parsed))[0]
        self.assertTrue(helper.could_flood(master, 31))

    def test_alarms_stop_at_the_cap(self):
        began = time.monotonic()
        fired = helper.alarm_firings(ics("FREQ=SECONDLY", alarm=True), CAL, START, END)
        self.assertLess(time.monotonic() - began, 2.0)
        self.assertLessEqual(len(fired), helper.MAX_OCCURRENCES)


if __name__ == "__main__":
    unittest.main()
