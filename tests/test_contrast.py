"""contrast.py ships inside each design skill; every copy must behave and match."""

from pathlib import Path
import re
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
EDITIONS = ("claude-code", "codex", "openbot")
MOBILE = [ROOT / edition / "skills/yb-mobile-design-system/scripts/contrast.py"
          for edition in EDITIONS]
SCRIPT = MOBILE[0]


def run(*arguments, script=SCRIPT):
    return subprocess.run([sys.executable, str(script), *arguments],
                          capture_output=True, text=True)


def ratio(result):
    return re.search(r"([0-9.]+):1", result.stdout).group(1)


class ContrastTests(unittest.TestCase):
    def test_ratio_just_below_the_text_threshold_fails(self):
        # 4.4993:1 was printed as 4.5 by the old inline formula: a false pass.
        result = run("1E8480:FFFFFF")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("4.499:1", result.stdout)
        self.assertIn("text FAIL", result.stdout)
        self.assertIn("large PASS", result.stdout)
        self.assertIn("nontext PASS", result.stdout)

    def test_printed_ratio_never_rounds_up(self):
        # 777777 on white is 4.478...; 767676 is 4.542...
        self.assertIn("4.478:1", run("777777:FFFFFF").stdout)
        self.assertEqual(run("767676:FFFFFF").returncode, 0)

    def test_black_on_white_is_twenty_one(self):
        result = run("000000:FFFFFF")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("21.000:1", result.stdout)

    def test_pair_kind_selects_the_threshold_for_the_exit_code(self):
        self.assertEqual(run("1E8480:FFFFFF:large").returncode, 0)
        self.assertEqual(run("1E8480:FFFFFF:nontext").returncode, 0)
        self.assertEqual(run("CCCCCC:FFFFFF:nontext").returncode, 1)
        self.assertEqual(run("000000:FFFFFF", "1E8480:FFFFFF").returncode, 1)

    def test_every_colour_notation(self):
        for foreground in ("#000", "000F", "000000FF", "rgb(0,0,0)",
                           "rgb(0 0 0)", "rgba(0, 0, 0, 1)", "rgb(0 0 0 / 100%)"):
            with self.subTest(foreground=foreground):
                result = run(f"{foreground}:#fff")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(ratio(result), "21.000")

    def test_foreground_alpha_is_composited_over_the_pair_background(self):
        # Half black on white renders as mid grey (about 4.00:1), not black (21:1).
        for foreground in ("00000080", "rgba(0,0,0,0.502)"):
            with self.subTest(foreground=foreground):
                result = run(f"{foreground}:FFFFFF")
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertTrue(ratio(result).startswith("4.00"), result.stdout)

    def test_translucent_background_needs_an_explicit_base(self):
        missing = run("000000:FFFFFF80")
        self.assertEqual(missing.returncode, 2)
        self.assertIn("--bg", missing.stderr)
        composed = run("--bg", "000000", "000000:FFFFFF80")
        self.assertEqual(composed.returncode, 0, composed.stdout + composed.stderr)

    def test_bad_input_is_an_error_not_a_pass(self):
        for pair in ("12345:FFFFFF", "red:FFFFFF", "FFFFFF", "000:FFF:huge",
                     "rgb(0,0):FFF", "rgb(300,0,0):FFF"):
            with self.subTest(pair=pair):
                self.assertEqual(run(pair).returncode, 2)
        self.assertEqual(run().returncode, 2)

    def test_all_copies_are_identical(self):
        copies = sorted(ROOT.glob("*/skills/*/scripts/contrast.py"))
        for path in MOBILE:
            self.assertIn(path, copies)
        self.assertEqual({path.read_bytes() for path in copies}, {SCRIPT.read_bytes()})


if __name__ == "__main__":
    unittest.main()
