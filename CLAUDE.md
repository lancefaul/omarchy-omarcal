# omarcal: notes for Claude

A CalDAV calendar widget for the Omarchy shell (`lancefaul.omarcal`), iCloud first. Read `PLAN.md`
first: architecture, measured numbers, the iCloud protocol quirks, the task list and the publishing
procedure. Plugin-wide lessons (reloading, settings, testing a shell plugin) are in the user-level
`omarchy-plugin-dev` skill.

**This file ships in the public tree** (a release copies the development tree): keep it free of
personal details, as every tracked file must be.

## Rules

- **The backlog is GitHub project 10** (`lancefaul/omarcal-dev` issues): work found, planned or done is an issue there; put `Closes #N` in
  the commit.
- **It is live from this checkout**, on whatever branch is checked out (the plugin folder is a
  symlink to this repo). Work in a worktree; QML needs `omarchy-restart-shell`.
- **Two remotes, two histories.** `dev` (private, every commit) is where work is pushed. `public`
  gets one squashed release commit per version, by PLAN.md's "Publishing" procedure only: a new
  commit on top, fast-forward, never an amend or a force-push, and never `master`'s history. The
  `v1.0.0` tag is bound to the marketplace listing and is frozen.
- **Before any push**, run PLAN.md's sweep: no real names, addresses, account identifiers or
  hostnames in any tracked file. The test fixture keeps a real month's shapes with every identity
  replaced; never regenerate it from a live calendar.
- **Test writes go only to the owner's personal test calendar**, never a shared one: other people get
  the notifications.
- **No pip dependencies.** libical (`ICalGLib-4.0`) does parsing and recurrence; the marketplace's
  security baseline flags package installs.
- **Don't relitigate the rewrite**: Evolution Data Server's connect timeout can't abort a wedged
  backend (PLAN.md). The old plugin is not coming back.
- **UI copies omedia-controls' patterns** (bordered buttons, bar-sourced colour, 2px rules,
  `PanelHero`, its browse row); measure against it rather than eyeballing.
- Tests: `./test/all` (every suite; offline). It unsets `QT_QPA_PLATFORMTHEME` itself (a session's gtk3 theme
  made qmltestrunner print nothing, which counted as a pass) and fails any suite with no `Totals:` line (#5).
  It also runs `tests/ipc-owner.sh` (~17 s, off-screen Quickshell): only one bar's widget may answer
  `qs ipc call omarcal`, since the bar builds BarWidget once per monitor and a second enabled `IpcHandler` logs "another
  handler is registered". Keep the `ipcOwner` binding and the `ipc-join` block in BarWidget.qml.
- **Calendar data from others is untrusted**: a shared calendar or an invitation can carry an event that repeats
  every second; recurrence expansion needs a per-event cap (#6). libical ignores a `foreach_recurrence` callback's
  `False` and folds long RRULE lines at 75 octets (unfold before parsing one by hand). Notification bodies are markup: escape them (#7),
  and double their backslashes, which `notify-send` undoes. One object must never stop the alerts: `alerts_due` skips one that throws, before it is
  stored: a stored row that can't be shown would throw at every check. Limits on popups count per event, or a
  shared one crowds out the person's own.
- **An all-day event's stored start is midnight UTC** (a date, `floating_date`). Anything counted from it, such as an
  alarm, goes through `all_day_alarm`, or it lands hours off outside UTC. Test in a non-UTC zone.
- **Change a property's parameters with libical** (`set_parameter_from_string`), never by splitting its line: a quoted
  name can hold a colon or semicolon (`CN="Bob: Home"`).
- **The panel's keyboard** is the shell's `PanelKeyCatcher`. A focused control gets each key first and what it
  leaves bubbles to the catcher (`Keys.BeforeItem` only orders the catcher's own handlers). Tab walks controls with
  `activeFocusOnTab`, Enter calls the focused item's `activate()`, letters go through `onTextKey`; Enter, arrows
  and letters are ignored while a field is typed in (`typing()`). No suite can load Panel.qml: `tests/lint` checks
  the source (one `id` per object). A new
  clickable needs `activeFocusOnTab`, `activate()`, a `FocusRing` and `Accessible.role`/`name`; buttons are
  `PanelButton`, never bare `Button` (its `focusable` defaults off). Views and their audits: `.claude/SCREENS.md`.

## Review

Before merging or shipping: the user-level `pre-merge-review` skill — `/code-review` on the
diff in a fresh context, `/security-review` when it touches network calls, credentials or the helper's update check, findings as Important / Nit / Pre-existing with file and line, every
finding answered, at most three rounds.

**Always needs the owner's eyes:** anything that writes to a calendar (PUT/DELETE, `If-Match`), credential storage, the update check, the test fixture, the public-release procedure.

**How to undo:** `git revert` on the working branch. A public release can't be unpublished: undo with a new release, by PLAN.md's procedure.

## Skills learn

Plugin-wide lessons go in `omarchy-plugin-dev`; omarcal's own go in this file or PLAN.md, in the same
commit. Never general advice, and never anything personal.

## Audits

**Audits:** untangle not yet (counted from 2026-11-07); state-machine-audit not yet (counted from 2026-11-07). Update with the area and date after each run (`untangle-codebase`, `state-machine-audit`); the monthly `audit-due` check reads this line.
