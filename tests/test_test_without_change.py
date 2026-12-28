"""The build-step skill's check that new tests fail without the change."""

import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / ".claude/skills/build-step/test-without-change.sh"
CHECK = "import sys; sys.path.insert(0, '.'); import app; sys.exit(app.double(2) != 4)\n"

pytestmark = pytest.mark.skipif(not shutil.which("sh"), reason="needs sh")


class Repo:
    """A small repo with a branch that has one staged change."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.git("init", "-q", "-b", "main")
        self.git("config", "core.autocrlf", "false")
        self.write("app.py", "def double(n):\n    return n\n")
        self.write("old.py", "used = False\n")
        self.write("tests/readme.txt", "")
        self.commit("start")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-qb", "step")
        self.write("app.py", "from extra.help import two\n\n\ndef double(n):\n    return n * two\n")
        self.write("extra/help.py", "two = 2\n")
        self.write("tests/check.py", CHECK)
        (folder / "old.py").unlink()
        self.git("add", "-A")

    def git(self, *words: str) -> str:
        who = ["-c", "user.name=x", "-c", "user.email=x@example.org"]
        command = ["git", *who, *words]
        done = subprocess.run(  # noqa: S603
            command, cwd=self.folder, check=True, capture_output=True, text=True
        )
        return done.stdout

    def commit(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def write(self, name: str, text: str) -> None:
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())

    def state(self) -> tuple[str, str, str, dict[str, tuple[bytes, int]]]:
        """Everything that the check has to leave alone, ignored files included."""
        files = {
            path.relative_to(self.folder).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns)
            for path in self.folder.rglob("*")
            if path.is_file() and path.parts[len(self.folder.parts)] != ".git"
        }
        status = self.git("--no-optional-locks", "status", "--porcelain", "--ignored")
        return self.git("write-tree"), self.git("rev-parse", "HEAD"), status, files

    def run(self, *words: str, **env: str) -> subprocess.CompletedProcess[str]:
        command = ["sh", str(SCRIPT), *words]
        return subprocess.run(  # noqa: S603
            command,
            cwd=self.folder,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, **env},
            check=False,
        )

    def prove(self, *command: str, **env: str) -> subprocess.CompletedProcess[str]:
        return self.run("tests/check.py", "--", *(command or ("python", "tests/check.py")), **env)


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path)


def test_a_real_test_fails_without_the_change(repo: Repo) -> None:
    before = repo.state()
    done = repo.prove()
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Left out: app.py extra/help.py old.py" in done.stdout
    assert repo.state() == before


def test_an_empty_test_is_caught(repo: Repo) -> None:
    repo.write("tests/check.py", "assert True\n")
    repo.git("add", "-A")
    done = repo.prove()
    assert done.returncode == 1
    assert "NOT PROVEN" in done.stdout


def test_local_files_are_never_touched(repo: Repo) -> None:
    """A file taken out of git but kept here, and a file that became a folder."""
    repo.git("rm", "-qf", "--cached", "app.py")
    repo.write("app.py", "mine = 'only here'\n")
    repo.write("old.py/local.db", "only here too")
    repo.write("old.py/code.py", "")
    repo.write(".gitignore", "/app.py\n*.db\n")
    repo.git("add", "-A")
    before = repo.state()
    assert (
        repo.prove("python", "-c", "import os, sys; sys.exit(os.path.exists('app.py'))").returncode
        == 0
    )
    assert repo.state() == before


def test_what_the_tests_write_stays_in_the_copy(repo: Repo) -> None:
    before = repo.state()
    write = "open('app.py', 'a').write('#'); open('new.txt', 'w').close()\n"
    done = repo.prove("python", "-c", CHECK + write)
    assert done.returncode == 0
    assert repo.state() == before


@pytest.mark.parametrize(
    ("spoil", "says"),
    [
        (lambda r: r.write("tests/helper.py", ""), "name them too"),
        (lambda r: r.write("app.py", "raise SystemExit(1)\n"), "don't pass in a clean copy"),
        (lambda r: r.write("app.py", "import missing\n"), "don't pass in a clean copy"),
    ],
)
def test_it_says_when_it_cannot_tell(repo: Repo, spoil: Callable[[Repo], None], says: str) -> None:
    spoil(repo)
    repo.git("add", "-A")
    done = repo.prove()
    assert (done.returncode, says in done.stdout) == (2, True), done.stdout


def test_a_test_that_is_not_staged(repo: Repo) -> None:
    repo.write("tests/other.py", "")
    assert "isn't staged" in repo.run("tests/other.py", "--", "python", "tests/other.py").stdout
    assert "tests/other.py" in repo.prove().stdout


def test_only_this_step_counts(repo: Repo) -> None:
    """An earlier step on the same branch is there in both copies."""
    repo.commit("step 1")
    repo.write("more.py", "")
    repo.write("tests/check2.py", CHECK)
    repo.git("add", "-A")
    done = repo.run("tests/check2.py", "--", "python", "tests/check2.py")
    assert done.returncode == 1, done.stdout
    assert "Left out: more.py" in done.stdout


def test_a_step_that_is_already_committed(repo: Repo) -> None:
    repo.commit("the step")
    assert repo.prove().returncode == 0
    assert repo.run("--from", "HEAD", "tests/check.py", "--", "python", "-V").returncode == 2


def test_a_merge_in_progress(repo: Repo) -> None:
    repo.commit("the step")
    repo.git("checkout", "-qb", "other", "main")
    repo.write("else.py", "")
    repo.commit("else")
    repo.git("checkout", "-q", "step")
    repo.git("merge", "-q", "--no-commit", "other")
    assert "a merge is going on" in repo.prove().stdout


def test_names_with_accents_and_spaces(repo: Repo) -> None:
    repo.write("tests/prüfung eins.py", "assert True\n")
    repo.git("add", "-A")
    name = "tests/prüfung eins.py"
    done = repo.run("tests/check.py", name, "--", "python", name)
    assert done.returncode == 1, done.stdout


def test_a_moved_test_and_a_package_list(repo: Repo) -> None:
    repo.git("rm", "-qf", "tests/check.py")
    repo.git("reset", "-q", "--hard")
    repo.write("tests/check.py", CHECK)
    repo.write("requirements.txt", "")
    repo.commit("on main")
    (repo.folder / "tests/unit").mkdir()
    repo.git("mv", "tests/check.py", "tests/unit/check.py")
    repo.write("requirements.txt", "one\n")
    repo.write("app.py", "def double(n):\n    return n * 2\n")
    repo.git("add", "-A")
    look = "import os; print(sorted(os.listdir('tests')), open('requirements.txt').read())\n"
    done = repo.run("tests/unit/check.py", "--", "python", "-c", look + CHECK)
    assert done.returncode == 0, done.stdout
    assert done.stdout.count("['readme.txt', 'unit'] one") == 2


def test_tools_cannot_climb_into_the_real_repo(repo: Repo) -> None:
    """npm, uv and pytest use the first package list they find in the folders above."""
    look = "import os; print(os.path.exists('package.json'))\n"
    repo.write("package.json", "{}")
    assert "package.json isn't in the copy" in repo.prove().stdout
    repo.git("add", "package.json")
    done = repo.prove("python", "-c", look + CHECK)
    assert done.returncode == 0, done.stdout
    assert done.stdout.count("\nTrue\n") == 2


def test_git_in_a_test_sees_only_the_copy(repo: Repo) -> None:
    look = "import subprocess as s; s.run(['git', 'config', 'made.by', 'test'], check=True)\n"
    done = repo.prove("python", "-c", look + CHECK)
    assert done.returncode == 0, done.stdout
    assert "made.by" not in repo.git("config", "--list")


def test_a_test_that_is_only_announced(repo: Repo) -> None:
    repo.write("tests/later.py", "raise SystemExit(1)\n")
    repo.git("add", "-N", "tests/later.py")
    done = repo.run("tests/later.py", "--", "python", "tests/later.py")
    assert (done.returncode, "git add -N" in done.stdout) == (2, True)


def test_a_test_that_only_works_once(repo: Repo, tmp_path_factory: pytest.TempPathFactory) -> None:
    once = f"import os; os.mkdir({(tmp_path_factory.mktemp('once') / 'x').as_posix()!r})"
    done = repo.prove("python", "-c", once)
    assert (done.returncode, "with it too" in done.stdout) == (2, True), done.stdout


def test_code_that_moved_out_of_a_test_folder(repo: Repo) -> None:
    repo.git("reset", "-q", "--hard")
    repo.write("fixtures/two.py", "two = 1\n")
    repo.write("app.py", "from fixtures.two import two\n\n\ndef double(n):\n    return n * two\n")
    repo.commit("on main")
    repo.git("mv", "fixtures/two.py", "two.py")
    repo.write("app.py", "from two import two\n\n\ndef double(n):\n    return n * two\n")
    repo.write("tests/check.py", "import sys; sys.path.insert(0, '.'); import app\n")
    repo.git("add", "-A")
    assert repo.prove().returncode == 1


def new_file(repo: Repo, check: str) -> None:
    repo.write("adder.py", "def add(a, b):\n    return a + b\n")
    repo.write("tests/check.py", "import sys; sys.path.insert(0, '.')\nimport adder\n" + check)
    repo.git("add", "-A")


def test_an_import_that_fails_is_not_proof(repo: Repo) -> None:
    new_file(repo, "assert True\n")
    done = repo.prove()
    assert (done.returncode, "--stub" in done.stdout) == (2, True), done.stdout


@pytest.mark.parametrize("command", [("-m", "pytest"), ("-m", "unittest")])
def test_an_import_that_fails_in_a_test_runner(repo: Repo, command: tuple[str, str]) -> None:
    body = "import unittest\nclass T(unittest.TestCase):\n    def test_it(self): pass\n"
    new_file(repo, body)
    done = repo.prove(sys.executable, *command, "tests/check.py")
    assert (done.returncode, "--stub" in done.stdout) == (2, True), done.stdout


def test_a_stand_in_for_a_new_file(repo: Repo, tmp_path_factory: pytest.TempPathFactory) -> None:
    stand_in = tmp_path_factory.mktemp("elsewhere") / "adder.py"
    stand_in.write_text("def add(a, b):\n    pass\n")
    words = ["--stub", "adder.py", stand_in.as_posix(), "tests/check.py", "--", "python"]
    new_file(repo, "assert adder.add(1, 2) == 3\n")
    before = repo.state()
    done = repo.run(*words, "tests/check.py")
    assert done.returncode == 0, done.stdout
    assert "With a stand-in for: adder.py" in done.stdout
    assert repo.state() == before
    new_file(repo, "adder.add(1, 2)\nassert True\n")
    assert repo.run(*words, "tests/check.py").returncode == 1


def test_a_stand_in_that_cannot_be_used(repo: Repo) -> None:
    for words, why in (
        (["nope.py", "app.py"], "isn't staged"),
        (["app.py", "nope.py"], "can't be read"),
        (["tests/readme.txt", "app.py"], "needs no stand-in"),
    ):
        done = repo.run("--stub", *words, "tests/check.py", "--", "python", "tests/check.py")
        assert (done.returncode, why in done.stdout) == (2, True), done.stdout


def test_a_deleted_file_with_the_name_of_a_test(repo: Repo) -> None:
    repo.git("reset", "-q", "--hard")
    repo.write("check.py", "two = 2\n")
    repo.write("app.py", "from check import two\n\n\ndef double(n):\n    return n * two\n")
    repo.commit("on main")
    repo.git("rm", "-q", "check.py")
    repo.write("app.py", "def double(n):\n    return n + n\n")
    repo.write("tests/check.py", "import sys; sys.path.append('.'); import app\n")
    repo.git("add", "-A")
    done = repo.run("tests/check.py", "--", "python", "-c", "import app")
    assert done.returncode == 1, done.stdout


def test_the_runs_share_one_time_limit(repo: Repo) -> None:
    if subprocess.run(["sh", "-c", "timeout --version"], capture_output=True).returncode:  # noqa: S607
        pytest.skip("no timeout command")
    nap = "import time; time.sleep(2.5)\n"
    done = repo.prove("python", "-c", nap + CHECK, TEST_WITHOUT_CHANGE_SECONDS="4")
    assert (done.returncode, "4 seconds in all" in done.stdout) == (2, True), done.stdout


def test_from_a_folder_inside_the_repo(repo: Repo) -> None:
    command = [
        "sh",
        str(SCRIPT),
        "check.py",
        "--",
        "python",
        "-c",
        "import os; os.chdir('..')\n" + CHECK,
    ]
    done = subprocess.run(  # noqa: S603
        command, cwd=repo.folder / "tests", capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stdout


def test_a_run_that_takes_too_long(repo: Repo) -> None:
    if subprocess.run(["sh", "-c", "timeout --version"], capture_output=True).returncode:  # noqa: S607
        pytest.skip("needs timeout")
    slow = "import os, time; os.path.exists('extra/help.py') or time.sleep(20)"
    done = repo.prove("python", "-c", slow, TEST_WITHOUT_CHANGE_SECONDS="3")
    assert done.returncode == 2
    assert "longer than 3 seconds" in done.stdout


def test_a_run_that_is_killed_leaves_only_its_own_folder(
    repo: Repo, tmp_path_factory: pytest.TempPathFactory
) -> None:
    signs = tmp_path_factory.mktemp("signs")
    wait = (
        "import pathlib, sys, time; signs = pathlib.Path(sys.argv[1])\n"
        "(signs / 'started').touch()\n"
        "while not (signs / 'end').exists(): time.sleep(0.05)\n"
        "(signs / 'ended').touch()\n"
    )
    status = repo.git("status", "--porcelain")
    command = ["sh", str(SCRIPT), "tests/check.py", "--", "python", "-c", wait, str(signs)]
    running = subprocess.Popen(  # noqa: S603
        command, cwd=repo.folder, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    wait_for(signs / "started")
    running.kill()
    running.wait(20)
    assert repo.git("status", "--porcelain") == status
    (signs / "end").touch()
    wait_for(signs / "ended")
    assert repo.prove().returncode == 0


@pytest.mark.skipif(os.name == "nt", reason="Windows can only kill")
def test_a_run_that_is_stopped_cleans_up_at_once(repo: Repo) -> None:
    before = repo.state()
    command = [
        "sh",
        str(SCRIPT),
        "tests/check.py",
        "--",
        "python",
        "-c",
        "import time; time.sleep(60)",
    ]
    running = subprocess.Popen(  # noqa: S603
        command, cwd=repo.folder, stdout=subprocess.PIPE, text=True
    )
    assert running.stdout and "With the change" in running.stdout.readline()
    time.sleep(0.5)
    running.terminate()
    assert running.wait(10) == 2
    assert repo.state() == before


def wait_for(sign: Path) -> None:
    end = time.monotonic() + 30
    while not sign.exists():
        assert time.monotonic() < end, f"no {sign.name}"
        time.sleep(0.05)
