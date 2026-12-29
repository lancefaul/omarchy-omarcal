import QtQuick
import QtTest
import "../Logic.js" as Logic

// What an alert says, and how long the panel waits between asking. The
// helper decides what is due; these are the words and the clock.
TestCase {
  name: "Alerts"

  // 2:00pm on Thursday 24 September 2026, local.
  readonly property var now: new Date(2026, 8, 24, 14, 0, 0).getTime()

  readonly property var cals: [{ url: "https://x/family/", color: "#ff0000", name: "Family" }]

  function alert(over) {
    var base = {
      key: "u1||0|1790000000", uid: "u1", rid: "",
      calendar: "Family", calendarUrl: "https://x/family/",
      title: "Piano lesson", at: iso(0), start: iso(15),
      allDay: false, popped: true, seen: false
    }
    for (var k in over) base[k] = over[k]
    return base
  }

  // A local ISO instant, so many minutes from `now`, offset and all — the
  // shape the helper emits.
  function iso(minutes) {
    var when = new Date(now + minutes * 60000)
    var tz = -when.getTimezoneOffset()
    var sign = tz < 0 ? "-" : "+"
    var pad = function (n) { return (n < 10 ? "0" : "") + n }
    return when.getFullYear() + "-" + pad(when.getMonth() + 1) + "-" + pad(when.getDate())
      + "T" + pad(when.getHours()) + ":" + pad(when.getMinutes()) + ":" + pad(when.getSeconds())
      + sign + pad(Math.floor(Math.abs(tz) / 60)) + ":" + pad(Math.abs(tz) % 60)
  }

  function test_the_wait_is_the_time_to_the_next_alarm() {
    // Five minutes off: wait five minutes.
    compare(Logic.alertWait(now / 1000 + 300, now), 300000)
    // Hours off: look again in a quarter of an hour anyway, in case the
    // phone added something in the meantime.
    compare(Logic.alertWait(now / 1000 + 9000, now), 15 * 60 * 1000)
    // Nothing in sight: the same quarter of an hour.
    compare(Logic.alertWait(0, now), 15 * 60 * 1000)
    // Already past, or a clock a moment behind: never a spin.
    compare(Logic.alertWait(now / 1000 - 60, now), 15000)
    compare(Logic.alertWait(now / 1000 + 1, now), 15000)
  }

  function test_how_far_off_the_event_is_said_as_a_person_would() {
    compare(Logic.alertLead(alert({ start: iso(15) }), now), "in 15 minutes")
    compare(Logic.alertLead(alert({ start: iso(1) }), now), "in 1 minute")
    compare(Logic.alertLead(alert({ start: iso(0) }), now), "now")
    compare(Logic.alertLead(alert({ start: iso(-9) }), now), "9 minutes ago")
    compare(Logic.alertLead(alert({ start: iso(120) }), now), "in 2 hours")
    compare(Logic.alertLead(alert({ start: iso(-1500) }), now), "1 day ago")
  }

  function test_an_all_day_event_counts_in_days_not_minutes() {
    compare(Logic.alertLead(alert({ allDay: true, start: "2026-09-24" }), now), "today")
    compare(Logic.alertLead(alert({ allDay: true, start: "2026-09-25" }), now), "tomorrow")
    compare(Logic.alertLead(alert({ allDay: true, start: "2026-09-27" }), now), "in 3 days")
    compare(Logic.alertLead(alert({ allDay: true, start: "2026-09-23" }), now), "yesterday")
  }

  function test_the_popup_says_what_and_when() {
    var said = Logic.alertNotification(alert({}), now, "12h")
    compare(said.title, "Piano lesson")
    compare(said.body, "02:15 PM · in 15 minutes · Family")
    compare(Logic.alertNotification(alert({}), now, "24h").body,
            "14:15 · in 15 minutes · Family")
    // An all-day event has no hour to give.
    compare(Logic.alertNotification(
              alert({ allDay: true, start: "2026-09-25" }), now, "12h").body,
            "All day tomorrow · Family")
    // A title is never empty on screen, whatever the event says.
    compare(Logic.alertNotification(alert({ title: "" }), now, "12h").title, "(No title)")
    // A title over two lines is flattened the way every other one is,
    // commas and all, rather than running off the side of the popup.
    compare(Logic.alertNotification(alert({ title: "Two\nlines" }), now, "12h").title,
            "Two, lines")
    // The body is markup to a notification server: a calendar's name is
    // escaped, so "&" shows and a tag stays text.
    compare(Logic.alertNotification(alert({ calendar: "Work & <b>Home</b>" }), now, "24h").body,
            "14:15 · in 15 minutes · Work &amp; &lt;b&gt;Home&lt;/b&gt;")
    // notify-send undoes backslash escapes in a body, so "\\074" would come
    // out as the "<" that was just escaped.
    compare(Logic.alertNotification(alert({ calendar: "\\074b>" }), now, "24h").body,
            "14:15 \u00b7 in 15 minutes \u00b7 \\\\074b&gt;")
  }

  function test_a_row_says_when_it_came_and_where_the_event_is() {
    var row = Logic.alertRow(alert({}), now, "12h", cals)
    compare(row.time, "02:00 PM")
    compare(row.title, "Piano lesson")
    compare(row.note, "Starts in 15 minutes · Family")
    compare(row.missed, false)
    // Past its start, the tense follows the event.
    compare(Logic.alertRow(alert({ start: iso(-20) }), now, "12h", cals).note,
            "Started 20 minutes ago · Family")
    // One that never reached the screen is marked as such.
    compare(Logic.alertRow(alert({ popped: false }), now, "12h", cals).missed, true)
    // And it carries what the panel needs to open the event itself.
    compare(Logic.alertRow(alert({}), now, "12h", cals).uid, "u1")
  }

  function test_rows_keep_their_order_and_skip_nothing() {
    var rows = Logic.alertRows([alert({}), alert({ title: "Piano" })], now, "12h", cals)
    compare(rows.length, 2)
    compare(rows[1].title, "Piano")
    compare(Logic.alertRows([], now, "12h", cals), [])
  }

  function test_the_count_on_the_bell_stays_short() {
    compare(Logic.alertCountLabel(0), "0")
    compare(Logic.alertCountLabel(3), "3")
    compare(Logic.alertCountLabel(12), "9+")
  }

  function test_an_empty_list_says_why_it_is_empty() {
    verify(Logic.alertsEmptyLine(true).indexOf("No alerts yet") === 0)
    verify(Logic.alertsEmptyLine(false).indexOf("off") > 0)
  }

  function test_a_row_carries_the_event_so_it_is_drawn_like_one() {
    var row = Logic.alertRow(alert({}), now, "12h", cals)
    compare(row.event.title, "Piano lesson")
    compare(row.event.color, "#ff0000", "the calendar's own colour, as the day list uses")
    // Start and end the same, so the time line reads as one time rather
    // than a range of no length.
    compare(row.event.start, row.event.end)
    compare(Logic.formatRange(row.event, "12h"), "02:15 PM")
    // What the day list cannot say goes under the title, a line each,
    // where an address would be: the calendar, then how far off it is.
    compare(row.metaLines, ["Family", "Starts in 15 minutes"])
    compare(Logic.alertRow(alert({ popped: false }), now, "12h", cals).metaLines,
            ["Family", "Starts in 15 minutes \u00b7 missed"])
    // Nothing empty is drawn when there is no calendar to name.
    compare(Logic.alertRow(alert({ calendar: "" }), now, "12h", cals).metaLines,
            ["Starts in 15 minutes"])
  }

  function test_a_row_can_open_the_event_it_reminded_about() {
    var row = Logic.alertRow(alert({}), now, "12h", cals)
    var seed = Logic.alertSeed(row, [{ url: "https://x/family/", color: "#ff0000" }])
    compare(seed.uid, "u1")
    compare(seed.color, "#ff0000", "headed the way the day list heads it")
    compare(seed.allDay, false)
    // A calendar the panel does not know still opens, without a colour.
    compare(Logic.alertSeed(row, []).color, "")
    compare(Logic.alertSeed(null, []), null)
  }

  function test_the_heading_counts_what_is_under_it() {
    compare(Logic.alertsSummary(0, true), "Nothing yet")
    compare(Logic.alertsSummary(1, true), "1 alert")
    compare(Logic.alertsSummary(4, true), "4 alerts")
    compare(Logic.alertsSummary(4, false), "Off \u00b7 nothing will be raised")
  }
}
