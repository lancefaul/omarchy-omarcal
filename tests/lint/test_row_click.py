"""A row's own click area must stop short of the control at its end.

DayEntry declares its MouseArea last, so it lies over everything in the
row — including a trailing control, whose clicks it then swallows. That is
how the alerts list lost its clear button the moment the button moved
inside the row. QML says nothing about it; this does.
"""
import os
import re
import unittest

PANEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "Panel.qml")


def component(text, name):
    """The body of an inline component, to its closing brace."""
    start = text.index("  component " + name + ":")
    depth, i = 0, start
    while True:
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
        i += 1


class RowClick(unittest.TestCase):
    def setUp(self):
        with open(PANEL) as src:
            self.entry = component(src.read(), "DayEntry")

    def test_the_row_has_a_trailing_slot(self):
        self.assertIn("property Component trailingControl", self.entry)

    def test_the_click_area_stops_at_the_trailing_control(self):
        area = self.entry[self.entry.index("MouseArea"):]
        self.assertNotIn("anchors.fill: parent", area,
                         "a filling MouseArea swallows the trailing control's clicks")
        self.assertTrue(re.search(r"anchors\.right:.*trailing\.left", area),
                        "the row's click area must end where the trailing control begins")


if __name__ == "__main__":
    unittest.main()
