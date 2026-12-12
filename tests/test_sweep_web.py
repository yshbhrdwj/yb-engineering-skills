"""Static sweep script shipped with the web design skill."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "claude-code/skills/yb-web-design-system/scripts/sweep-web.sh"


@unittest.skipIf(os.name == "nt" or not shutil.which("sh"), "needs a POSIX shell")
class WebSweepTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = Path(self.temporary.name) / "my site"
        self.project.mkdir()

    def tearDown(self):
        self.temporary.cleanup()

    def write(self, relative, text):
        path = self.project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run_script(self, *arguments, env=None):
        return subprocess.run(["sh", str(SCRIPT), *arguments],
                              cwd=self.project, capture_output=True, text=True, env=env)

    def counts(self, *arguments):
        result = self.run_script(*(arguments or (".",)))
        self.assertEqual(result.returncode, 0, result.stderr)
        return {name: int(count) for name, count in
                re.findall(r"^== (.+): ([0-9]+)$", result.stdout, re.M)}

    def test_raw_colors_but_not_fragment_links(self):
        self.write("a.css", "a { color: #fff; background: #1E8480; border-color: #11223344 }\n"
                            "b { color: var(--fg) }\n")
        self.write("a.html", '<a href="#faq-section">x</a>\n<a href="#main">y</a>\n')
        self.assertEqual(self.counts()["Raw color"], 1)

    def test_pixel_type_sizes_in_css_jsx_and_utilities(self):
        self.write("a.css", "a { font-size: 14px }\nb { font-size:13.5px }\nc { font-size: 1rem }\n")
        self.write("b.tsx", "const s = { fontSize: 14 };\n"
                            '<p className="text-[13px]" />\n')
        self.assertEqual(self.counts()["Pixel type size"], 4)

    def test_removed_outline(self):
        self.write("a.css", "a { outline: none }\nb { outline:0 }\nc { outline: 0.5px solid }\n"
                            "d { outline: 2px solid }\n")
        self.write("b.tsx", "const s = { outline: 'none' };\n"
                            '<input className="focus:outline-none" />\n')
        self.assertEqual(self.counts()["Removed outline"], 4)

    def test_full_viewport_height(self):
        self.write("a.css", "a { height: 100vh }\nb { height: 100dvh }\n")
        self.write("b.jsx", '<div className="min-h-screen" />\n')
        self.assertEqual(self.counts()["Full viewport height"], 2)

    def test_disabled_zoom(self):
        self.write("a.html", '<meta content="width=device-width, user-scalable=no">\n'
                             '<meta content="width=device-width, maximum-scale=1.0">\n'
                             '<meta content="width=device-width, maximum-scale=10">\n')
        self.write("layout.tsx", "export const viewport = { userScalable: false };\n")
        self.assertEqual(self.counts()["Disabled zoom"], 3)

    def test_click_handlers_on_div_and_span(self):
        self.write("a.tsx", "<div onClick={go}>x</div>\n<span className='a' onClick={go} />\n"
                            "<button onClick={go} />\n<divider onClick={go} />\n")
        self.write("b.vue", '<div @click="go">x</div>\n')
        self.assertEqual(self.counts()["Click on div or span"], 3)

    def test_important_and_menu_role(self):
        self.write("a.css", "a { margin: 0 !important }\n")
        self.write("a.tsx", '<nav role="menu" />\n')
        counts = self.counts()
        self.assertEqual(counts["Important override"], 1)
        self.assertEqual(counts["Menu role"], 1)

    def test_skips_dependencies_build_output_and_minified_files(self):
        for relative in ("node_modules/x/a.css", "dist/a.css", ".next/a.css", "app.min.css",
                         ".venv/lib/a.css", "venv/a.css", "lib/site-packages/a.css",
                         "dist-e2e/assets/a.css", "target/a.css"):
            self.write(relative, "a { outline: none }\n")
        self.write("src/a.css", "a { outline: none }\n")
        self.assertEqual(self.counts()["Removed outline"], 1)

    def test_limit_filter_and_changed_files(self):
        self.write("a.css", "a { height: 100vh }\n" * 25)
        self.write("b.css", "a { height: 100vh }\n")
        self.write("c.css", "a { height: 100vh }\n")
        short = self.run_script("a.css", "b.css", "--only", "viewport")
        self.assertIn("== Full viewport height: 26", short.stdout)
        self.assertEqual(short.stdout.count("100vh"), 3)
        self.assertIn("over 20", short.stdout)
        self.assertNotIn("Raw color", short.stdout)
        full = self.run_script("a.css", "--only", "viewport", "--all")
        self.assertEqual(full.stdout.count("100vh"), 25)

    def test_grep_error_fails_the_sweep(self):
        self.write("src/a.css", "a { color: #abc }\n")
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
            result = self.run_script(".", env=dict(env, FAILING_GREP_OPTION="--exclude-dir=node_modules"))
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("simulated grep failure", result.stderr)
            self.assertIn("cannot run this sweep", result.stderr)
            self.assertEqual(result.stdout, "")
        # A grep that fails during one check stops the sweep instead of reporting a zero count.
        with self.subTest(stage="check"):
            result = self.run_script(".", env=dict(env, FAILING_GREP_OPTION="--exclude=*.min.*"))
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("simulated grep failure", result.stderr)
            self.assertIn("Raw color", result.stderr)
            self.assertNotIn("== Raw color:", result.stdout)

    def test_bad_input_is_an_error(self):
        for arguments in ((), ("missing",), (".", "--only"), (".", "--nope")):
            with self.subTest(arguments=arguments):
                result = self.run_script(*arguments)
                self.assertEqual(result.returncode, 2)
                self.assertTrue(result.stderr)


if __name__ == "__main__":
    unittest.main()
