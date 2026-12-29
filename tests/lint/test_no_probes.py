"""No temporary probe may be committed.

Aiming a screenshot or reading a panel's state from outside needs a scrap
of QML that has no business in the plugin. It is marked where it is added;
this makes sure it leaves again.
"""
import glob
import os
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
MARK = "TEMPORARY" + "-PROBE"


class NoProbes(unittest.TestCase):
    def test_no_qml_file_carries_a_probe(self):
        left = []
        for path in glob.glob(os.path.join(ROOT, "*.qml")):
            with open(path) as src:
                if MARK in src.read():
                    left.append(os.path.basename(path))
        self.assertEqual(left, [], "temporary probes left in place")


if __name__ == "__main__":
    unittest.main()
