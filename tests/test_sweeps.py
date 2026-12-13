"""Static sweep scripts shipped with the design skills."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
MOBILE = ROOT / "claude-code/skills/yb-mobile-design-system/scripts/sweep-mobile.sh"


class SweepCase(unittest.TestCase):
    script = None

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = Path(self.temporary.name) / "my app"
        self.project.mkdir()

    def tearDown(self):
        self.temporary.cleanup()

    def write(self, relative, text):
        path = self.project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run_script(self, *arguments, env=None):
        return subprocess.run(["sh", str(self.script), *arguments],
                              cwd=self.project, capture_output=True, text=True, env=env)

    def counts(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        return {name: int(count) for name, count in
                re.findall(r"^== (.+): ([0-9]+)$", result.stdout, re.M)}


@unittest.skipIf(os.name == "nt" or not shutil.which("sh"), "needs a POSIX shell")
class MobileSweepTests(SweepCase):
    script = MOBILE

    def test_double_and_single_quotes_both_count(self):
        self.write("src/a.tsx", 'const a = { position: "absolute", alignItems: "center" };\n'
                                "const b = { position: 'absolute', alignItems: 'center' };\n")
        counts = self.counts(self.run_script("rn", "."))
        self.assertEqual(counts["Positioned or bottom-pinned"], 2)
        self.assertEqual(counts["Centered rows"], 2)

    def test_expo_app_config_theme_pinning_is_found(self):
        self.write("app.json", '{ "expo": { "userInterfaceStyle": "light" } }\n')
        counts = self.counts(self.run_script("rn", "."))
        self.assertEqual(counts["Theme pinning"], 1)

    def test_following_the_system_theme_and_tabular_figures_are_not_flagged(self):
        self.write("src/a.tsx", "const scheme = useColorScheme();\n"
                                "const s = { fontVariant: ['tabular-nums'] };\n")
        counts = self.counts(self.run_script("rn", "."))
        self.assertEqual(counts["Theme pinning"], 0)
        self.assertEqual(counts["Number formatting"], 0)

    def test_shows_three_hits_per_pattern_unless_asked_for_all(self):
        self.write("src/a.tsx", "<Text numberOfLines={1} />\n" * 25)
        short = self.run_script("rn", "src", "--only", "truncation")
        self.assertEqual(self.counts(short), {"Truncation": 25})
        self.assertEqual(short.stdout.count("numberOfLines"), 3)
        self.assertIn("over 20", short.stdout)
        full = self.run_script("rn", "src", "--only", "truncation", "--all")
        self.assertEqual(full.stdout.count("numberOfLines"), 25)

    def test_takes_several_changed_files_and_skips_dependencies(self):
        self.write("src/a.tsx", "<Modal />\n")
        self.write("src/b.tsx", "<Modal />\n")
        self.write("src/c.tsx", "<Modal />\n")
        self.write("node_modules/x/d.tsx", "<Modal />\n")
        self.assertEqual(self.counts(self.run_script("rn", "src/a.tsx", "src/b.tsx"))["Overlays"], 2)
        self.assertEqual(self.counts(self.run_script("rn", "."))["Overlays"], 3)

    def test_other_stacks(self):
        self.write("lib/a.dart", "final c = Color(0xFF000000);\n")
        self.write("App/A.swift", "Text(x).font(.system(size: 12))\n")
        self.write("app/A.kt", "Icon(i, contentDescription = null)\n")
        self.assertEqual(self.counts(self.run_script("flutter", "."))["Raw color"], 1)
        self.assertEqual(self.counts(self.run_script("swiftui", "."))["Raw type size"], 1)
        self.assertEqual(self.counts(self.run_script("compose", "."))["Unnamed icons and images"], 1)

    def test_grep_error_fails_the_sweep(self):
        self.write("src/a.tsx", "const c = '#abc';\n")
        bin_dir = Path(self.temporary.name) / "bin"
        bin_dir.mkdir()
        grep = bin_dir / "grep"
        grep.write_text(
            "#!/bin/sh\n"
            "for argument do\n"
            "  if [ \"$argument\" = \"$FAILING_GREP_OPTION\" ]; then\n"
            "    echo 'simulated grep failure' >&2\n"
            "    exit 2\n"
            "  fi\n"
            "done\n"
            "exec \"$REAL_GREP\" \"$@\"\n",
            encoding="utf-8",
        )
        grep.chmod(0o755)
        env = dict(os.environ, PATH=f"{bin_dir}{os.pathsep}{os.defpath}{os.pathsep}{os.environ.get('PATH', '')}",
                   REAL_GREP=shutil.which("grep"))
        # A grep without the sweep's own options (BusyBox) is caught before any count is printed.
        with self.subTest(stage="options"):
            result = self.run_script("rn", ".", env=dict(env, FAILING_GREP_OPTION="--exclude-dir=node_modules"))
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("simulated grep failure", result.stderr)
            self.assertIn("cannot run this sweep", result.stderr)
            self.assertEqual(result.stdout, "")
        # A grep that fails during one check stops the sweep instead of reporting a zero count.
        with self.subTest(stage="check"):
            result = self.run_script("rn", ".", env=dict(env, FAILING_GREP_OPTION="--include=app.json"))
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("simulated grep failure", result.stderr)
            self.assertIn("Theme pinning", result.stderr)
            self.assertNotIn("== Theme pinning:", result.stdout)
            self.assertIn("== Raw color: 1", result.stdout)

    def test_bad_input_is_an_error(self):
        for arguments in (("cobol", "."), ("rn",), ("rn", "missing"), ()):
            with self.subTest(arguments=arguments):
                result = self.run_script(*arguments)
                self.assertEqual(result.returncode, 2)
                self.assertTrue(result.stderr)


if __name__ == "__main__":
    unittest.main()
