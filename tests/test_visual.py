import pathlib
import shutil
import sys
import tempfile
import unittest
import zipfile
from argparse import Namespace

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import assembly_cli as cli


class VisualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import render_ikea_pdf
        except SystemExit as exc:
            raise unittest.SkipTest(str(exc))
        cls.pdf = render_ikea_pdf

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.job = pathlib.Path(tmp.name)
        self.args = Namespace(job=self.job)
        shutil.copytree(ROOT / "examples/visuals", self.job / "visuals")
        self.plan = cli.read_json(ROOT / "examples/board-plan.json")
        self.path = self.job / "plan.json"
        cli.save_json(self.path, self.plan)

    def test_blind_and_stale(self):
        self.pdf.emit(self.job)
        cli.cmd_blind(self.args)
        with zipfile.ZipFile(self.job / "output/blind-review.zip") as bundle:
            self.assertEqual(set(bundle.namelist()), {"manual.pdf", "review.txt"})
            self.assertIn("× 4", bundle.read("review.txt").decode("utf-8"))
        self.plan["steps"][0]["title"] += "!"
        cli.save_json(self.path, self.plan)
        with self.assertRaisesRegex(ValueError, "已變更"):
            cli.cmd_blind(self.args)

    def test_missing_images(self):
        (self.job / "visuals/S002.png").rename(self.job / "unused.png")
        self.pdf.emit(self.job)
        with self.assertRaisesRegex(ValueError, "缺圖"):
            cli.cmd_blind(self.args)

    def test_too_long(self):
        self.plan["steps"][2]["instructions"] = "請檢查" * 800
        cli.save_json(self.path, self.plan)
        with self.assertRaisesRegex(ValueError, "拆步"):
            self.pdf.emit(self.job)
        self.assertFalse((self.job / "output/IKEA_Layout_DRAFT.pdf").exists())
