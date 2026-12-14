"""T-07: deploy/mops-deploy.sh <commit> puts one version of main in production.

GitHub Actions runs it on the server over SSH, as root, with a key that can do
nothing else. So the script trusts only commits of main, and a version that
does not start is replaced by the one before it.

The tests use a real git repository and a fake `docker` that writes down how it
was called.
"""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "mops-deploy.sh"

# Logs its arguments and the version in .env at that moment. A line in `fail`
# (a part of "<command> @<version>", where * matches anything) makes it fail.
FAKE_DOCKER = """#!/usr/bin/env bash
tag=$(sed -n 's/^TAG=//p' "$MOPS_DIR/.env")
echo "$* @$tag" >> "$FAKE_LOG"
while read -r pattern; do
  [[ -n $pattern && "$* @$tag" == *$pattern* ]] && { echo "fake docker: failed" >&2; exit 1; }
done < "$FAKE_FAIL"
[[ "$*" == *pg_dump* ]] && echo "dump"
exit 0
"""


def git(repo: Path, *args: str) -> str:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
    return subprocess.run(
        ["git", *identity, *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


class Server:
    def __init__(self, root: Path) -> None:
        self.repo = root / "repo"
        self.dir = root / "mops"
        self.log = root / "docker.log"
        self.fail = root / "fail"
        (self.repo / "deploy").mkdir(parents=True)
        self.dir.mkdir()
        self.log.touch()
        self.fail.touch()
        git(self.repo, "init", "-q", "-b", "main")

        bin_dir = root / "bin"
        bin_dir.mkdir()
        (bin_dir / "docker").write_text(FAKE_DOCKER)
        (bin_dir / "docker").chmod(0o755)
        self.env = {
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "HOME": str(root),
            "MOPS_DIR": str(self.dir),
            "MOPS_REPO": str(self.repo),
            "MOPS_STATE": str(root / "state"),
            "FAKE_LOG": str(self.log),
            "FAKE_FAIL": str(self.fail),
        }

    def commit(self, compose: str, caddyfile: str = "site v1") -> str:
        (self.repo / "deploy" / "docker-compose.yml").write_text(compose)
        (self.repo / "deploy" / "Caddyfile").write_text(caddyfile)
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", compose)
        return git(self.repo, "rev-parse", "HEAD")

    def running(self, version: str, compose: str, caddyfile: str = "site v1") -> None:
        """The state left by the deployment before."""
        (self.dir / "docker-compose.yml").write_text(compose)
        (self.dir / "Caddyfile").write_text(caddyfile)
        (self.dir / ".env").write_text(f"SITE_ADDRESS=example.org\nPOSTGRES_PASSWORD=a&b/c\nTAG={version}\n")

    def deploy(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(SCRIPT), *args], env=self.env, capture_output=True, text=True, timeout=60)

    def calls(self, word: str = "") -> list[str]:
        return [line for line in self.log.read_text().splitlines() if word in line]

    def files(self) -> dict[str, str]:
        return {name: (self.dir / name).read_text() for name in ("docker-compose.yml", "Caddyfile", ".env")}


@pytest.fixture
def server(tmp_path: Path) -> Server:
    return Server(tmp_path)


@pytest.fixture
def versions(server: Server) -> tuple[str, str]:
    """Two versions of main; the first one is running."""
    old, new = server.commit("compose v1"), server.commit("compose v2")
    server.running(old, "compose v1")
    return old, new


# --- a normal deployment ----------------------------------------------------------


def test_a_commit_of_main_is_deployed(server, versions):
    _, new = versions

    result = server.deploy(new)

    assert result.returncode == 0, result.stderr
    assert server.files() == {
        "docker-compose.yml": "compose v2",
        "Caddyfile": "site v1",
        # the passwords stay as they are, whatever characters they have
        ".env": f"SITE_ADDRESS=example.org\nPOSTGRES_PASSWORD=a&b/c\nTAG={new}\n",
    }
    assert new in result.stdout


def test_the_images_are_downloaded_before_anything_is_restarted(server, versions):
    _, new = versions

    server.deploy(new)

    steps = [line for line in server.calls() if " pull" in line or " up " in line]
    assert len(steps) == 2
    assert " pull" in steps[0] and steps[0].endswith(f"@{new}")
    assert " up " in steps[1] and steps[1].endswith(f"@{new}")
    # never built on the server, and it only counts if the containers are healthy
    assert "--no-build" in steps[1]
    assert "--wait" in steps[1]


def test_env_stays_readable_only_by_its_owner(server, versions):
    (server.dir / ".env").chmod(0o600)

    assert server.deploy(versions[1]).returncode == 0

    assert (server.dir / ".env").stat().st_mode & 0o777 == 0o600


def test_the_web_server_restarts_only_for_a_new_caddyfile(server, versions):
    server.deploy(versions[1])
    assert server.calls("restart web") == []

    changed = server.commit("compose v2", caddyfile="site v2")
    assert server.deploy(changed).returncode == 0

    assert len(server.calls("restart web")) == 1
    assert server.files()["Caddyfile"] == "site v2"


def test_an_older_version_of_main_can_be_deployed_again(server, versions):
    old, new = versions
    server.deploy(new)

    assert server.deploy(old).returncode == 0

    assert server.files()["docker-compose.yml"] == "compose v1"
    assert f"TAG={old}\n" in server.files()[".env"]


# --- what is refused ----------------------------------------------------------------


@pytest.mark.parametrize(
    "version",
    [
        "",
        "latest",
        "main",
        "HEAD",
        "abc1234",
        "g" * 40,
        "a" * 41,
        "--help",
        "$(touch hacked)",
        "a" * 40 + "; id",
        "a" * 40 + "\nid",
    ],
)
def test_anything_but_a_full_commit_id_is_refused(server, versions, version):
    before = server.files()

    result = server.deploy(version)

    assert result.returncode == 2
    assert "full commit id" in result.stderr
    assert server.calls() == []
    assert server.files() == before


def test_exactly_one_argument(server, versions):
    assert server.deploy().returncode == 2
    assert server.deploy(versions[1], versions[0]).returncode == 2
    assert server.calls() == []


def test_a_commit_that_is_not_on_main_is_refused(server, versions):
    """The repository is public: anyone can open a pull request, and GitHub
    serves its commits from the same address."""
    git(server.repo, "switch", "-q", "-c", "someone-elses-branch")
    foreign = server.commit("compose with a surprise")
    git(server.repo, "switch", "-q", "main")
    before = server.files()

    result = server.deploy(foreign)

    assert result.returncode != 0
    assert "main" in result.stderr
    assert server.calls() == []
    assert server.files() == before


# --- when something fails -----------------------------------------------------------


def test_a_failed_download_leaves_the_running_version_alone(server, versions):
    before = server.files()
    server.fail.write_text(" pull\n")

    assert server.deploy(versions[1]).returncode != 0

    assert len(server.calls(" pull")) == 1
    assert server.files() == before
    assert server.calls(" up ") == []


def test_a_version_that_does_not_start_is_replaced_by_the_one_before(server, versions):
    old, new = versions
    before = server.files()
    server.fail.write_text(f" up *@{new}\n")

    result = server.deploy(new)

    assert result.returncode != 0
    assert server.files() == before
    assert [line.rsplit("@", 1)[1] for line in server.calls(" up ")] == [new, old]
    assert old in result.stderr


def test_the_accounts_are_backed_up_before_the_new_version_starts(server, versions):
    """The new version may change the database. Arrivals and timetables are left
    out: they can be computed again from the collector's files."""
    server.deploy(versions[1])

    calls = server.calls()
    dump = next(i for i, line in enumerate(calls) if "pg_dump" in line)
    start = next(i for i, line in enumerate(calls) if " up " in line)
    assert dump < start
    assert "--exclude-table-data=arrivals" in calls[dump]
    assert "--exclude-table-data=stop_times" in calls[dump]
    backups = list((server.dir / "backups").iterdir())
    assert [backup.read_text() for backup in backups] == ["dump\n"]
    assert backups[0].stat().st_mode & 0o077 == 0


def test_without_a_backup_nothing_is_changed(server, versions):
    before = server.files()
    server.fail.write_text("pg_dump\n")

    assert server.deploy(versions[1]).returncode != 0

    assert server.files() == before
    assert server.calls(" up ") == []
    assert list((server.dir / "backups").iterdir()) == []


def test_only_the_last_ten_backups_are_kept(server, versions):
    backups = server.dir / "backups"
    backups.mkdir()
    for n in range(12):
        (backups / f"202611{n + 1:02d}T000000Z.dump").write_text("old")

    server.deploy(versions[1])

    names = sorted(path.name for path in backups.iterdir())
    assert len(names) == 10
    assert names[0] == "20261104T000000Z.dump"


def test_two_deployments_never_run_at_the_same_time(server, versions):
    state = Path(server.env["MOPS_STATE"])
    state.mkdir()
    holder = subprocess.Popen(["flock", "--no-fork", str(state / "lock"), "sleep", "30"])
    try:
        while subprocess.run(["flock", "-n", str(state / "lock"), "true"]).returncode == 0:
            pass
        result = server.deploy(versions[1])
    finally:
        holder.terminate()
        holder.wait()

    assert result.returncode != 0
    assert "another deployment" in result.stderr
    assert server.calls() == []
