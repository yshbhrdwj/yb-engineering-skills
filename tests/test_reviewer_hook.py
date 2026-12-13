"""Reviewer Bash guard: every command is only parsed by the hook, never executed."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "claude-code/hooks/yb_reviewer_bash.py"

BLOCKED = (
    # redirection
    "echo x > app.py", "cat a >> README.md", "printf x>out", "pytest 2> errors.log",
    "pytest &> all.log", "echo x >| app.py", "echo x >& app.py", "cat <<'EOF' > app.py\nx\nEOF",
    'echo x > "$REPO/app.py"', "echo x > ~/.bashrc", 'echo x > "$TMPDIR/../project/app.py"',
    # file tools
    "tee notes.txt", "git diff | tee -a review.log", "sed -i s/a/b/ app.py", "sed -i.bak -e s/a/b/ app.py",
    "sed -Ei s/a/b/ app.py", "sed --in-place s/a/b/ app.py", "perl -pi -e s/a/b/ app.py",
    "rm -rf src", "rm /etc/hosts", "mv app.py other.py", 'mv app.py "$TMPDIR/app.py"',
    'cp "$TMPDIR/x" app.py', "ln -s /etc/hosts hosts", "touch marker", "mkdir out",
    "truncate -s 0 app.py", "dd if=/dev/zero of=app.py", "patch -p1", "find . -name '*.pyc' -delete",
    "find . -type f -exec rm {} +", "ls | xargs rm",
    # git and gh
    "git commit -am x", "git push", 'git -C "$TMPDIR/copy" push', "git add .", "git checkout -- app.py",
    "git reset --hard", "git stash", "git stash pop", "git branch -D old", "git branch new",
    "git tag v1", "git config user.name x", "git remote add o url", "git worktree add ../w",
    "git clone https://example.invalid/r.git", "git diff --output=app.py", "git -c alias.x=commit x",
    "gh pr checkout 7", "gh pr merge 7",
    # wrappers and nesting
    "bash -c 'rm app.py'", 'sh -c "echo x > app.py"', "eval rm app.py", 'echo "$(rm app.py)"',
    "echo `rm app.py`", "true && rm app.py", "(rm app.py)", "env X=1 rm app.py", "timeout 5 git push",
    "sudo -u root rm app.py", "env -S 'rm app.py'", "if true; then rm app.py; fi", "true\nrm app.py",
    "diff <(rm app.py) other", "echo 'unterminated",
    'rm -rf "$TMPDIR"', "rm -rf /tmp", "gh -R o/r pr merge 7", "echo rm app.py | sh", "bash <<'EOF'\nrm app.py\nEOF",
    # in-place, function bodies and xargs replacement
    "sed -I '' s/keep/gone/ victim", "sed -I.bak s/a/b/ app.py", "function f { rm victim; }; f",
    "function f() { rm victim; }; f", "echo victim | xargs -J % rm %",
    # runner options whose value is a separate word
    "nice --adjustment 5 rm app.py", "ls | xargs -0n 1 rm", "ls | xargs --max-args 1 rm", "env -iu X rm app.py",
    "env -iS 'rm app.py'", "sudo -D /tmp rm app.py", "timeout -vs KILL 60 rm app.py", "time -o /tmp/t rm app.py",
    "coproc gate { rm app.py; }", "env -iu X gh pr merge 7", "nice --adjustment 5 git push",
    # a reassigned TMPDIR is not the temporary folder
    'TMPDIR=.; echo x > $TMPDIR/victim', 'export TMPDIR=$PWD && rm $TMPDIR/victim',
    'for TMPDIR in .; do rm "$TMPDIR/victim"; done', 'unset TMPDIR; rm -rf "$TMPDIR/src"',
    'read TMPDIR <<< .; rm "$TMPDIR/victim"', 'TMPDIR=.; y=$(echo x > "$TMPDIR/victim")',
    "env TMPDIR=. sh -c 'echo x > $TMPDIR/victim'",
    # gh and fetch forms that move branches
    "gh pr -R o/r checkout 7", "gh pr --repo o/r checkout 7", "gh pr --repo=o/r merge 7", "gh co 7",
    "git fetch . +HEAD:refs/heads/other", "git fetch . HEAD:refs/heads/other", "git fetch -f origin",
    "git fetch --force origin",
    # writing forms next to the newly allowed reading forms
    "git archive -o app.py HEAD", "git archive --output=app.py HEAD", "git archive HEAD | tar -x",
    "tar xf a.tar -C src", "git apply p.diff", "git apply --check --apply p.diff",
    "git symbolic-ref HEAD refs/heads/x", "git symbolic-ref -d HEAD",
    "cat <<EOF\n$(rm app.py)\nEOF", "cat <<EOF\n`rm app.py`\nEOF", "cat <<EOF\nx\nEOF\nrm app.py",
    "cat <<EOF > app.py\nx\nEOF", "[[ -f a ]] > app.py", "(( 1 )) > app.py", "[[ $(rm app.py) ]]",
    "(( $(rm app.py) ))", "'[['; rm app.py; ']]'", "[[ a ]]; rm app.py", "((rm app.py) )",
    "bash /dev/stdin <<EOF\nrm app.py\nEOF", "source /dev/stdin <<'EOF'\nrm app.py\nEOF",
    "echo x # it's\nrm app.py", "cat <<'EOF'\nit's\nEOF\n# '\nrm app.py\n# '",
    # wildcards that could leave the temporary folder
    "rm -rf /tmp/*", 'rm -rf "$TMPDIR"/*', "rm -rf /tmp/yb/.*/src", "rm -rf /tmp/yb/{../..,a}/src",
    "find /tmp -delete",
    # ANSI quoting and quoted keywords must not hide the command that follows
    "echo $'\\''; rm app.py #'", "$'\\x72m' app.py", "'if' [[ ; rm app.py; ]]",
)

ALLOWED = (
    "git status --short", "git diff main...HEAD", "git log --oneline | head -5", "git show HEAD:app.py",
    "git branch -vv", "git branch --contains HEAD", "git tag -l 'v*'", "git remote -v",
    "git stash list", "git config --get user.name", "git config user.name", "git worktree list",
    "git fetch origin", "git -C sub log", "gh pr view 7", "gh pr diff 7", "gh api repos/o/r/pulls/1",
    "grep -rn '>' src", 'grep -- "->" app.py', "awk '$1 > 2' data", "echo 'rm -rf /'",
    "echo done # > app.py", "pytest -q 2>&1 | tail -5", "pytest >/dev/null 2>&1", "echo x >&2",
    'pytest -q > "$TMPDIR/out.txt"', "pytest > ${TMPDIR}/out.txt", "git diff | tee /tmp/yb-review.log",
    'mkdir -p "$TMPDIR/review" && cp -r src "$TMPDIR/review"', 'rm -rf "${TMPDIR}/review"',
    'git clone . "$TMPDIR/copy"', 'git -C "$TMPDIR/copy" checkout -q HEAD~1',
    'find "$TMPDIR/review" -type f -exec rm {} +', "find . -name '*.py'", "sed -n 1,10p app.py",
    "cat <<'EOF'\nrm -rf src > app.py\nEOF", "command -v rm", "python3 -m unittest -q",
    "perl -MList::Util=sum -e 'print 1'", 'sed -i s/a/b/ "$TMPDIR/review/app.py"',
    'perl -pi -e s/a/b/ "$TMPDIR/review/app.py"', 'ls src | xargs -I {} cp {} "$TMPDIR/review"',
    'cp -r src "$TMPDIR"', "gh -R o/r pr view 7",
    "[[ b > a ]]", "[[ -f x && b < a ]] && echo y", "if (( $(wc -l < f) > 500 )); then echo big; fi",
    "for ((i=0; i<3; i++)); do echo $i; done", "echo $((1<<2))",
    "cat <<EOF\n> quoted line\nit's\nEOF", "python3 - <<EOF\nif 2 > 1: print(1)\nEOF",
    "cat <<\\EOF\nrm x > y\nEOF", "cat <<-EOF\n\tit's > here\n\tEOF\necho done",
    'echo "$(cat <<EOF\nit\'s\nEOF\n)"',
    "mkdir -p /tmp/yb && git archive HEAD | tar -x -C /tmp/yb", 'git archive -o "$TMPDIR/a.tar" HEAD',
    "git apply --check p.diff", "git apply --stat p.diff", "git show-branch", "git symbolic-ref --short HEAD",
    "git symbolic-ref HEAD", "git fetch --depth 1 https://example.invalid/r.git", "git fetch origin main",
    'echo "$TMPDIR" && grep -r TMPDIR src', "TMPDIR=/elsewhere pytest -q", "gh pr -R o/r view 7",
    "echo $'it\\'s > x'",
    'rm -rf "$TMPDIR"/review/*', "rm -f /tmp/yb-review/*.log", 'rm "$TMPDIR"/review/{a,b}',
)


@unittest.skipIf(os.name == "nt", "POSIX paths and shell syntax")
class ReviewerBashHookTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="yb-reviewer-")
        self.addCleanup(self.temporary.cleanup)
        base = Path(self.temporary.name).resolve()
        self.repo, self.scratch = base / "project", base / "scratch"
        self.repo.mkdir()
        self.scratch.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.pop("CLAUDE_PROJECT_DIR", None)
        self.env.update(TMPDIR=str(self.scratch), REPO=str(self.repo), PYTHONDONTWRITEBYTECODE="1")
        subprocess.run(["git", "init", "-q", str(self.repo)], env=self.env, check=True)

    def run_hook(self, command, agent="yb-reviewer", cwd=None):
        payload = {"cwd": str(cwd or self.repo), "tool_name": "Bash", "tool_input": {"command": command}}
        if agent is not None:
            payload["agent_type"] = agent
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload),
                              capture_output=True, text=True, env=self.env, timeout=10)

    def test_reviewer_writes_outside_temporary_folders_are_blocked(self):
        for command in BLOCKED:
            with self.subTest(command=command):
                result = self.run_hook(command)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("yb-reviewer-guard:", result.stderr)

    def test_reading_and_scratch_work_is_allowed(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                result = self.run_hook(command)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_guard_applies_only_to_the_reviewer_agents(self):
        self.assertEqual(self.run_hook("rm -rf src", agent="yb-ui-reviewer").returncode, 2)
        for agent in (None, "general-purpose", "Explore", ""):
            with self.subTest(agent=agent):
                self.assertEqual(self.run_hook("rm -rf src && git push", agent=agent).returncode, 0)

    def test_repository_inside_a_temporary_folder_stays_protected(self):
        for command in (f"rm {self.repo}/app.py", f"echo x > {self.repo}/app.py"):
            with self.subTest(command=command):
                self.assertEqual(self.run_hook(command, cwd=self.repo).returncode, 2)
        self.assertEqual(self.run_hook(f"echo x > {self.scratch}/ok").returncode, 0)
        inner = self.repo / "sub"
        inner.mkdir()
        self.assertEqual(self.run_hook("echo x > ../app.py", cwd=inner).returncode, 2)

    def test_wildcards_cannot_remove_a_protected_repository_in_a_temporary_folder(self):
        parent = self.scratch / "x"
        repo = parent / "repo"
        repo.mkdir(parents=True)
        (repo / "app.py").write_text("keep\n")
        subprocess.run(["git", "init", "-q", str(repo)], env=self.env, check=True)
        for command in (
            f"rm -rf {parent}/*", f"rm -rf {parent}/rep?", f"rm -rf {parent}/[r]epo", f"rm -rf {parent}/{{repo,y}}",
            'rm -rf "$TMPDIR"/x/*', f"rm {parent}/*/app.py", f"echo x > {parent}/re*/app.py",
            f"truncate -s 0 {parent}/*/app.py", f"find {parent}/* -delete", f"mv {parent}/* {self.scratch}/gone",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.run_hook(command, cwd=repo).returncode, 2)
        self.assertEqual(self.run_hook(f"rm -rf {self.scratch}/other/*", cwd=repo).returncode, 0)

    def test_temporary_folder_nested_in_another_cannot_be_removed_whole(self):
        outer = tempfile.TemporaryDirectory(prefix="yb-reviewer-", dir="/tmp")
        self.addCleanup(outer.cleanup)
        parent = Path(outer.name).resolve()
        scratch = parent / "scratch"
        scratch.mkdir()
        self.env["TMPDIR"] = str(scratch)
        for command in ('rm -rf "$TMPDIR"', 'rm -rf "$TMPDIR"/*', f"rm -rf {parent}", f"mv {parent} {parent}-old"):
            with self.subTest(command=command):
                self.assertEqual(self.run_hook(command).returncode, 2)
        self.assertEqual(self.run_hook('rm -rf "$TMPDIR/review"').returncode, 0)

    def test_wildcards_cannot_follow_a_link_into_the_repository(self):
        (self.repo / "app.py").write_text("keep\n")
        (self.scratch / "link").symlink_to(self.repo)
        for command in (f"rm {self.scratch}/li*/app.py", f"echo x > {self.scratch}/l?nk/app.py"):
            with self.subTest(command=command):
                self.assertEqual(self.run_hook(command).returncode, 2)

    def test_no_bytecode_is_written_next_to_the_hook(self):
        before = set((ROOT / "claude-code/hooks").rglob("*.pyc"))
        env = {k: v for k, v in self.env.items() if k != "PYTHONDONTWRITEBYTECODE"}
        self.env = env
        self.run_hook("git status")
        self.assertEqual(set((ROOT / "claude-code/hooks").rglob("*.pyc")), before)


if __name__ == "__main__":
    unittest.main()
