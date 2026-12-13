from pathlib import Path
import json
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import dimensions


class BoardDimensions(unittest.TestCase):
    def setUp(self):
        p = json.loads((ROOT/"examples/board-plan.json").read_text(encoding="utf8"))
        self.step = p["steps"][0]
        self.board = p["components"][0]["size_mm"]

    def scene(self):
        return dimensions.layout(self.step, self.board)

    def test_visible_dimensions_and_center_alignment(self):
        root = ET.fromstring(dimensions.svg(self.scene()))
        labels = [t.text for t in root.findall("text")]
        self.assertEqual(labels.count("40"), 2)
        self.assertEqual(labels.count("30"), 2)
        self.assertIn("4 × Ø5  貫穿", labels)
        circles = root.findall("circle")
        self.assertEqual(len(circles), 4)
        for c in circles:
            for axis in "xy":
                v = c.get("c"+axis)
                self.assertTrue(any(l.get(axis+"1")==l.get(axis+"2")==v
                                    for l in root.findall("line")))

    def test_asymmetric_decimal(self):
        for h in self.step["holes"]:
            if h["x"] == 560:
                h["x"] = 559.9
        labels = [t.text for t in ET.fromstring(dimensions.svg(self.scene())).findall("text")]
        self.assertIn("40.1", labels)
        self.assertEqual(labels.count("40"), 1)

    def test_no_grouping_mixed_depth(self):
        self.step["holes"][0]["depth"] = 10
        self.assertIsNone(self.scene())

    def test_no_grouping_incomplete_grid(self):
        self.step["holes"].pop()
        self.assertIsNone(self.scene())

    def test_refuse_long_label(self):
        self.step["holes"][0]["id"] = "A123456789"
        self.assertIsNone(self.scene())

    def test_blind_holes(self):
        for hole in self.step["holes"]:
            hole["depth"] = 12
        self.assertIn("深 12", dimensions.svg(self.scene()))
