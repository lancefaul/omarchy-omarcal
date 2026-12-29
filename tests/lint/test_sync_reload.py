"""A finished sync must read the event list back, always.

The sync used to call `reload()` only when it had fetched something itself,
so a cache changed by anything else — a queued change sent on the way in,
another copy of the helper — left the panel showing its old list until a
calendar was toggled off and on. Nothing in QML notices that; this does.
"""
import os
import re
import unittest

SERVICE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "Service.qml")


def handler(text, name):
    """The body of `name`'s onExited, as lines."""
    lines = text.split("\n")
    start = next(i for i, l in enumerate(lines) if l.strip().startswith("property Process " + name))
    end = next((i for i, l in enumerate(lines[start + 1:], start + 1)
                if re.match(r"^  property ", l)), len(lines))
    body = lines[start:end]
    at = next(i for i, l in enumerate(body) if l.strip().startswith("onExited"))
    return body[at + 1:]


def unguarded(lines, call):
    """True if `call` is made as a plain statement, not under any condition."""
    depth = 0
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(call) and depth == 0 and not stripped.startswith("if"):
            return True
        depth += line.count("{") - line.count("}")
        if re.match(r"^\s*(if|for|while)\b.*[^{]$", line) and "}" not in line:
            continue  # a one-line body follows; it cannot be our statement
    return False


class SyncReload(unittest.TestCase):
    def setUp(self):
        with open(SERVICE) as src:
            self.text = src.read()

    def test_a_finished_sync_always_reloads(self):
        self.assertTrue(unguarded(handler(self.text, "syncProc"), "root.reload()"),
                        "syncProc must call root.reload() unconditionally")


if __name__ == "__main__":
    unittest.main()
