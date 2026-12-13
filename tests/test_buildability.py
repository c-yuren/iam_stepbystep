import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import assembly_cli as cli


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.plan = cli.read_json(ROOT / "examples/board-plan.json")
        self.steps = self.plan["steps"]
        self.holes = self.steps[0]["holes"]

    def blocked(self, text):
        report = cli.evaluate(self.plan)
        self.assertFalse(report["release_ready"])
        self.assertIn(text, str(report["blockers"]))

    def test_complete_and_reviewed(self):
        self.assertFalse(cli.evaluate(self.plan)["blockers"])
        for step in self.steps:
            step["review"] = {"approved": True}
        self.assertTrue(cli.evaluate(self.plan)["release_ready"])

    def test_missing_operation(self):
        self.steps.pop(0)
        self.blocked("H1, H2, H3, H4")

    def test_late_drilling(self):
        self.steps.reverse()
        self.blocked("安裝前缺少鑽孔")

    def test_missing_point(self):
        del self.holes[1]["x"]
        self.blocked("孔位")

    def test_missing_depth(self):
        del self.holes[1]["depth"]
        self.blocked("孔深")

    def test_invalid_depth(self):
        self.holes[0]["depth"] = 18
        self.blocked("盲孔")

    def test_over_edge(self):
        self.holes[0]["x"] = 1
        self.blocked("超出板面")

    def test_duplicate(self):
        self.holes.append(self.holes[0])
        self.blocked("重複鑽孔")

    def test_unknown(self):
        self.steps[0]["uses"] = ["unknown"]
        self.assertFalse(cli.evaluate(self.plan)["valid"])

    def test_unfinished(self):
        self.steps.append(dict(self.steps[1], id="S004", action="fasten",
                               uses=["Panel:1"], add=[], stage="temporary"))
        self.blocked("終鎖")

    def test_no_tools(self):
        self.steps[0]["tools"] = []
        self.blocked("工具")

    def test_same_location(self):
        self.holes[1]["x"] = self.holes[0]["x"]
        self.blocked("孔心重複")

    def test_conflicting_codes(self):
        self.plan["components"][-1]["spec"] = "another size"
        self.blocked("相同料號")

    def test_wrong_diameter(self):
        self.holes[0]["diameter"] = 8
        self.blocked("H1 diameter")

    def test_wrong_position(self):
        self.holes[0]["x"] = 55
        self.blocked("H1 x")

    def test_missing_reference(self):
        del self.plan["components"][0]["hole_specs"]
        self.blocked("hole_specs")
