"""Epic #184 (S3/S4): the deployment-as-code artifacts must not drift silently.

The systemd unit, the deploy-gate script, and the bootstrap are production
configuration living in the repo. These golden-string tests pin their
load-bearing lines — the same pattern as the wire-contract guard tests: a
change to any pinned value is a deliberate decision, not a refactor casualty.
"""

import re
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.layer4_infra

_ROOT = Path(__file__).parent.parent
_UNIT = (_ROOT / "deployment" / "views-crafdapi.service").read_text()
_GATE = (_ROOT / "scripts" / "checkout-deploy-tag.sh").read_text()
_BOOTSTRAP = (_ROOT / "deployment" / "bootstrap.sh").read_text()


def _exec_start(unit: str) -> str:
    """The ExecStart command as systemd reads it: continued while a line ends in a backslash,
    skipping comment lines (`#` or `;`) inside it."""
    lines = unit.split("\n")
    i = next(n for n, line in enumerate(lines) if line.startswith("ExecStart="))
    parts, line = [], lines[i][len("ExecStart="):]
    while True:
        parts.append(line.rstrip().rstrip("\\"))
        if not line.rstrip().endswith("\\"):
            return " ".join(parts)
        i += 1
        while lines[i].lstrip().startswith(("#", ";")):
            i += 1
        line = lines[i]


class TestSystemdUnit:
    def test_runs_as_the_service_account(self):
        assert "User=views-crafdapi-deploy" in _UNIT

    def test_start_passes_the_deploy_gate(self):
        assert "ExecStartPre=" in _UNIT and "checkout-deploy-tag.sh" in _UNIT

    def test_serves_the_factory_app_on_localhost_8001(self):
        command = _exec_start(_UNIT)
        assert "views_crafdapi.managers.api:create_app" in command
        assert "--factory" in command
        # #236: open requests get a limited time, so the lifespan shutdown always runs, and
        # systemd's stop limit covers the whole stop.
        # The flag must be on the ExecStart command itself (continuation lines joined), not in a
        # comment.
        graceful = re.findall(r"--timeout-graceful-shutdown[ =](\S+)", command)
        assert graceful == ["30"]
        # systemd takes the last TimeoutStopSec line, so there must be exactly one, in seconds.
        # systemd reads it only in the [Service] section; anywhere else it is ignored.
        service = re.search(r"^\[Service\]$(.*?)(?=^\[|\Z)", _UNIT, re.M | re.S)[1]
        stops = re.findall(r"^\s*TimeoutStopSec\s*=(.*)$", _UNIT, re.M)
        assert len(stops) == 1 and stops[0].strip().isdigit()
        assert re.search(r"^\s*TimeoutStopSec\s*=", service, re.M)
        # Settings that would override that limit, or stop the service some way other than one
        # SIGTERM to uvicorn (which runs the lifespan shutdown), must not be in the unit.
        for setting in ("TimeoutSec", "KillSignal", "RestartKillSignal", "FinalKillSignal",
                        "KillMode", "ExecStop", "SendSIGKILL", "SendSIGHUP"):
            assert not re.search(rf"^\s*{setting}\s*=", _UNIT, re.M), setting
        from views_crafdapi.managers.api import CrafdApiManager
        assert int(stops[0]) >= int(graceful[0]) + CrafdApiManager._STOP_WAIT_SECONDS + 10
        assert re.findall(r"--host[ =](\S+)", command) == ["127.0.0.1"]  # nginx upstream contract — never 0.0.0.0
        # Port 8001, NOT 8000: crafdapi co-hosts with faoapi (:8000) on the same box;
        # a shared port would make the two services' units collide (address in use).
        assert re.findall(r"--port[ =](\S+)", command) == ["8001"]

    def test_self_heals_and_survives_reboot(self):
        assert "Restart=always" in _UNIT
        assert "WantedBy=multi-user.target" in _UNIT

    def test_credentials_come_from_the_env_file(self):
        assert "EnvironmentFile=/home/views-crafdapi-deploy/.env.crafdapi" in _UNIT


class TestDeployGateScript:
    def test_fails_loud(self):
        assert "set -euo pipefail" in _GATE

    def test_tag_file_convention_matches_version_endpoint(self):
        """The gate and GET /version must read the same file, so the served
        version is verifiable remotely (S4 x S6)."""
        from views_crafdapi import version as version_mod
        assert version_mod._DEFAULT_DEPLOY_TAG_FILE == "~/.views-crafdapi-deploy-tag"
        assert ".views-crafdapi-deploy-tag" in _GATE
        assert "CRAFDAPI_DEPLOY_TAG_FILE" in _GATE  # same override env var

    def test_verifies_the_tag_exists_before_checkout(self):
        assert "git fetch --tags" in _GATE
        assert "rev-parse -q --verify" in _GATE

    def test_pins_the_environment_to_the_lockfile(self):
        assert "uv sync --frozen" in _GATE

    def test_refuses_a_tag_that_mismatches_the_package_version(self):
        """The gate fails loud if the checked-out tag != the package's declared
        version, so GET /version can never disagree with the deployed tag
        (epic #100 postmortem: a tag cut without a version bump served silently
        under the wrong label)."""
        assert 'v$INSTALLED" != "$TAG"' in _GATE
        assert "does not match package version" in _GATE
        assert "exit 1" in _GATE


class TestReleaseVersionConsistency:
    """Static, CI-time defense against tag/version drift: pyproject and the lock
    must agree on the package's own version. Complements the deploy-gate check
    (which additionally binds the git tag) by catching drift before a tag exists."""

    def _pyproject_version(self) -> str:
        import tomllib

        data = tomllib.loads((_ROOT / "pyproject.toml").read_text())
        return data["project"]["version"]

    def _lock_version(self) -> str:
        import tomllib

        lock = tomllib.loads((_ROOT / "uv.lock").read_text())
        pkg = next(p for p in lock["package"] if p["name"] == "views-crafdapi")
        return pkg["version"]

    def test_pyproject_and_lock_declare_the_same_version(self):
        assert self._pyproject_version() == self._lock_version(), (
            "pyproject.toml and uv.lock disagree on the package version — run `uv lock` "
            "after bumping the version, or a --frozen deploy will drift"
        )


class TestBootstrap:
    def test_creates_the_dedicated_service_account(self):
        assert "useradd -m -s /bin/bash" in _BOOTSTRAP
        assert 'SVC_USER="views-crafdapi-deploy"' in _BOOTSTRAP

    def test_deploy_key_is_read_only_by_instruction(self):
        assert "READ-ONLY deploy key" in _BOOTSTRAP

    def test_requires_an_explicit_release_tag(self):
        assert 'RELEASE_TAG="${RELEASE_TAG:-}"' in _BOOTSTRAP
        assert "v0.1.0" not in _BOOTSTRAP

    # þing-01 #275 / PLATFORM-001 D2: the credential origin moved off the laptop `.env`.
    def test_credentials_no_longer_copied_from_a_personal_env(self):
        # the retired copy-chain: no personal home path, no grep-from-a-SOURCE_ENV origin.
        assert "/home/sonja" not in _BOOTSTRAP
        assert "SOURCE_ENV" not in _BOOTSTRAP

    def test_coordinates_read_from_the_owned_registry(self):
        assert "coordinate_registry.toml" in _BOOTSTRAP
        assert "registry_to_env.py" in _BOOTSTRAP  # read + emit, never copy the file

    def test_the_settings_file_holds_no_key(self):
        # #263: the shared project's reader key is gone; part2 writes coordinates only, and the
        # server's own key has its own private file (`serverkey`, ADR-044). Checked on part2's
        # own text, so a key under any name, required or written there, fails.
        body = re.search(r"^part2\(\) \{\n(.*?)^\}", _BOOTSTRAP, re.M | re.S)[1]
        part2 = "\n".join(line for line in body.splitlines() if not line.strip().startswith("#"))
        # Exactly two things go into the settings file: the registry-version stamp and the
        # registry's coordinates. Anything else written there, under any name, fails.
        written = re.search(r"if ! \{\n(.*?)\n\s*\} \| sudo tee \"\$_tmp_env\"", part2, re.S)[1]
        lines = [line.strip().rstrip("&").strip() for line in written.splitlines() if line.strip()]
        assert len(lines) == 2, lines
        assert lines[0].startswith("printf 'APPWRITE_REGISTRY_VERSION=%s\\n'"), lines[0]
        assert lines[1] == ('sudo -u "$SVC_USER" "${REPO_DIR}/.venv/bin/python" '
                            '"${REPO_DIR}/deployment/registry_to_env.py" "${APPWRITE_REGISTRY}"'), lines[1]
        # Private, and never loosened afterwards.
        assert re.findall(r"chmod (\S+)", part2) == ["600"], re.findall(r"chmod (\S+)", part2)
        # Nothing but the version to install is required from the environment, in any form.
        required = (set(re.findall(r'(?:\[|test) -[nz] "\$\{?(\w+)(?::-)?\}?"', part2))
                    | set(re.findall(r"\$\{(\w+):\?", part2)))
        assert required == {"RELEASE_TAG"}, required
        # No command in part2 handles a key under any name (comments are excluded above).
        assert "KEY" not in part2.upper(), [line for line in part2.splitlines() if "KEY" in line.upper()]
        # The settings file is written once, never appended to, and never copied anywhere: the
        # only commands that touch it are these.
        assert part2.count(" tee ") == 1 and "tee -a" not in part2 and ">>" not in part2
        assert not re.search(r"^\s*(?:sudo\s+(?:-u\s+\S+\s+)?)?(?:cp|install|dd)\s", part2, re.M), \
            "part2 copies no file"
        uses = [line.strip() for line in part2.splitlines() if "$_tmp_env" in line]
        allowed = ("_tmp_env=", "sudo chmod 600", "} | sudo tee", "sudo rm -f", "N=$(sudo grep -c",
                   "if ! _absent=", "sudo chown", "sudo mv \"$_tmp_env\" \"${SVC_HOME}/.env.crafdapi\"")
        assert all(any(u.startswith(a) for a in allowed) for u in uses), uses
        assert "APPWRITE_DATASTORE" not in _BOOTSTRAP


class TestRegistryToEnv:
    """þing-01 #275: the registry→coordinates extraction emits non-secret coordinates only."""

    _FIXTURE = """
[meta]
contract = "PLATFORM-001"

[connection.APPWRITE_ENDPOINT]
class = "connection"
value = "https://example.appwrite.io/v1"

[target.APPWRITE_CRAFD_BUCKET_ID]
class = "target"
value = "unfao_bucket"

[secret.APPWRITE_DATASTORE_API_KEY]
class = "secret"
issued_by = "operator"
note = "no value — a slot"

[excluded.APPWRITE_CRAFD_APPROVED_FILE_IDS]
class = "policy"
"""

    def _coords(self, tmp_path):
        import importlib.util

        reg = tmp_path / "registry.toml"
        reg.write_text(self._FIXTURE)
        spec = importlib.util.spec_from_file_location(
            "registry_to_env", _ROOT / "deployment" / "registry_to_env.py"
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.coordinates(str(reg))

    def test_emits_connection_and_target_coordinates(self, tmp_path):
        lines = self._coords(tmp_path)
        assert "APPWRITE_ENDPOINT=https://example.appwrite.io/v1" in lines
        assert "APPWRITE_CRAFD_BUCKET_ID=unfao_bucket" in lines

    def test_never_emits_a_secret_or_an_exclusion(self, tmp_path):
        blob = "\n".join(self._coords(tmp_path))
        # a secret slot has no value; it must never appear, by name or otherwise.
        assert "APPWRITE_DATASTORE_API_KEY" not in blob
        # eligibility exclusions are governed elsewhere and are not coordinates.
        assert "APPWRITE_CRAFD_APPROVED_FILE_IDS" not in blob


class TestRestartLoopIsBounded:
    """The deploy gate's refusals are deterministic, so an unbounded retry retries forever.

    `Restart=always` + `RestartSec=5` against a tag that does not exist on origin, or a
    tag/version mismatch, means the service 502s indefinitely while `systemctl status` reports
    `activating` rather than `failed` — the shape of the 47-minute incident on 2026-08-15.
    """

    def _unit(self):
        import configparser
        cfg = configparser.ConfigParser(strict=False)
        cfg.optionxform = str
        cfg.read_string(_UNIT)
        return cfg

    def test_start_limit_directives_are_in_the_unit_section_not_service(self):
        """systemd >= 229 reads these from [Unit]. Under [Service] they are IGNORED — the
        hardening would be present in the file and absent in effect, which is worse than
        missing. Ubuntu 24.04 ships systemd 255."""
        cfg = self._unit()
        for key in ("StartLimitIntervalSec", "StartLimitBurst"):
            assert cfg.has_option("Unit", key), f"{key} must be under [Unit]"
            assert not cfg.has_option("Service", key), (
                f"{key} is under [Service], where systemd >= 229 ignores it silently"
            )

    def test_the_retry_budget_is_finite(self):
        cfg = self._unit()
        assert int(cfg.get("Unit", "StartLimitBurst")) > 0
        assert int(cfg.get("Unit", "StartLimitIntervalSec")) > 0

    def test_start_has_a_timeout(self):
        """Without this a hung `uv sync`/`git fetch` in ExecStartPre blocks forever, and the
        burst limit never trips because no attempt ever completes."""
        cfg = self._unit()
        assert cfg.has_option("Service", "TimeoutStartSec"), (
            "ExecStartPre does network I/O; an untimed start can hang indefinitely"
        )
        assert int(cfg.get("Service", "TimeoutStartSec")) > 0


class TestMemoryCeiling:
    """The memory limits must clear the measured start-up peak and leave the system room.

    Measured 2026-08-21 (v0.5.1): peak at start 7.3 G. The service runs alone on a 32 GB server
    (Hetzner CCX33, since November 2026); no other service shares it.
    """

    COLD_PEAK_G = 7.3
    BOX_G = 32
    OS_RESERVE_G = 4      # OS, nginx, page cache, and room to log in over ssh

    def _unit(self):
        import configparser
        cfg = configparser.ConfigParser(strict=False)
        cfg.optionxform = str
        cfg.read_string(_UNIT)
        return cfg

    @staticmethod
    def _gb(value: str) -> float:
        assert value.endswith("G"), f"expected a G-suffixed size, got {value!r}"
        return float(value[:-1])

    def test_a_hard_ceiling_and_no_soft_one(self):
        """MemoryHigh without swap slows the service to a crawl while it still looks running;
        a clean stop at MemoryMax is restarted by systemd (review 2026-11-18)."""
        cfg = self._unit()
        assert cfg.has_option("Service", "MemoryMax"), "no MemoryMax in the unit file"
        assert not cfg.has_option("Service", "MemoryHigh"), "MemoryHigh is back in the unit"
        assert cfg.get("Service", "MemorySwapMax") == "0", "MemorySwapMax=0 is missing"

    def test_the_ceiling_clears_the_measured_cold_start(self):
        """A limit above everyday use but below the start-up peak kills the service on every
        restart (C-263)."""
        mx = self._gb(self._unit().get("Service", "MemoryMax"))
        assert mx >= self.COLD_PEAK_G * 1.2, (
            f"MemoryMax={mx}G leaves under 20% headroom over the measured start-up peak "
            f"{self.COLD_PEAK_G}G"
        )

    def test_the_ceiling_leaves_the_system_room(self):
        mx = self._gb(self._unit().get("Service", "MemoryMax"))
        assert mx + self.OS_RESERVE_G <= self.BOX_G, (
            f"MemoryMax={mx}G + {self.OS_RESERVE_G}G for the system is over the "
            f"{self.BOX_G} GB server"
        )


class TestDeployGateWithoutGitHub:
    """#212: a fetch that fails starts from the tag already on the server, and serves exactly that
    tag; only a refusal from origin (a refused key or login, a missing repository) stops the start. The gate runs for real in a scratch repo with a stand-in `uv`, isolated from
    the developer's git settings."""

    UNREACHABLE = "http://127.0.0.1:1/views-crafdapi.git"   # nothing listens on port 1: refused

    @staticmethod
    def _env(tmp_path, extra=None):
        home = tmp_path / "home"
        git_path = shutil.which("git")
        assert git_path, "these tests run the real deploy gate and need git on PATH"
        env = {"HOME": str(home), "PATH": f"{home}/.local/bin:{os.path.dirname(git_path)}:/usr/bin:/bin",
               "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
        env.update(extra or {})
        return env

    @staticmethod
    def _git(repo, env, *args):
        return subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t",
                               "-c", "commit.gpgsign=false", *args],
                              check=True, capture_output=True, text=True, env=env).stdout.strip()

    @staticmethod
    def _script(tmp_path, name, body):
        path = tmp_path / name
        path.write_text("#!/usr/bin/env bash\n" + body + "\n")
        path.chmod(0o755)
        return str(path)

    def _server(self, tmp_path, tag, origin, version="0.0.1", extra_env=None, git_config=None,
                before_gate=None, offline_sync_fails=False, uv_fails_on=None):
        repo = tmp_path / "repo"
        (repo / "scripts").mkdir(parents=True)
        (repo / "scripts" / "checkout-deploy-tag.sh").write_text(_GATE)
        home = tmp_path / "home"
        (home / ".local" / "bin").mkdir(parents=True)
        env = self._env(tmp_path)
        git = lambda *a: self._git(repo, env, *a)   # noqa: E731
        git("init", "-q")
        git("commit", "-q", "--allow-empty", "-m", "tagged")
        git("tag", "v0.0.1")
        tagged = git("rev-parse", "HEAD")
        git("commit", "-q", "--allow-empty", "-m", "after the tag")   # HEAD is not on the tag
        git("remote", "add", "origin", origin)
        for key, value in (git_config or {}).items():
            git("config", key, value)
        # `uv sync` does nothing; `uv run ... python -c ...` prints the package version.
        offline = 'if [ "$1" = sync ] && [[ " $* " == *" --offline "* ]]; then echo "no network for package x" >&2; exit 1; fi' \
            if offline_sync_fails else ""
        if uv_fails_on:
            offline += f'\nif [ "$1" = {uv_fails_on} ]; then echo broken >&2; exit 1; fi'
        # Every uv call is recorded, so a test can see whether it ran offline.
        self._script(home / ".local" / "bin", "uv",
                     f'echo "$*" >> {tmp_path}/uv-calls\n{offline}\n'
                     f'if [ "$1" = run ]; then echo "warning: a uv notice" >&2; echo VERSION={version}; '
                     f'echo "warning: printed after the version" >&2; fi')
        tag_file = tmp_path / "tag"
        tag_file.write_text(tag + "\n")
        if before_gate:
            before_gate(repo)
        result = subprocess.run(
            ["bash", str(repo / "scripts" / "checkout-deploy-tag.sh")], capture_output=True, text=True,
            env=self._env(tmp_path, {"CRAFDAPI_DEPLOY_TAG_FILE": str(tag_file), **(extra_env or {})}),
        )
        return result, git("rev-parse", "HEAD"), tagged

    def _origin(self, tmp_path):
        """A reachable origin whose v0.0.1 points at a different commit (a re-cut tag)."""
        origin = tmp_path / "origin"
        origin.mkdir()
        env = self._env(tmp_path)
        self._git(origin, env, "init", "-q")
        self._git(origin, env, "commit", "-q", "--allow-empty", "-m", "re-cut")
        self._git(origin, env, "tag", "v0.0.1")
        return origin, self._git(origin, env, "rev-parse", "HEAD")

    def _served_from_disk(self, result, head, tagged):
        assert result.returncode == 0, result.stderr
        calls = (Path(result.args[1]).parents[2] / "uv-calls").read_text().splitlines()
        assert all("--offline" in c for c in calls), calls     # no network assumed after a failed fetch
        assert "could not fetch tags from origin" in result.stderr
        assert "serving tag v0.0.1" in result.stdout and "origin NOT checked" in result.stdout
        assert head == tagged          # it serves the tag, not whatever was checked out

    def test_a_refused_connection_serves_the_tag_on_the_server(self, tmp_path):
        self._served_from_disk(*self._server(tmp_path, "v0.0.1", self.UNREACHABLE))

    def test_a_name_lookup_failure_serves_the_tag_on_the_server(self, tmp_path):
        """DNS down: the case the gate most needs to survive."""
        result, head, tagged = self._server(tmp_path, "v0.0.1", "http://no-such-host.invalid/repo.git")
        self._served_from_disk(result, head, tagged)
        assert "resolve host" in result.stderr.lower()

    @pytest.mark.parametrize("ssh_says", [
        "Timeout, server github.com not responding.",               # ssh keep-alive gave up
        "kex_exchange_identification: read: Connection reset by peer",
        "Connection closed by 140.82.121.4 port 22",
        "fatal: unable to access 'https://github.com/x/': The requested URL returned error: 503",
        "fatal: unable to access 'https://github.com/x/': The requested URL returned error: 429",
        "fatal: unable to access 'https://github.com/x/': OpenSSL SSL_read: SSL_ERROR_SYSCALL, errno 0",
        "fatal: early EOF",
        "fatal: unable to access 'https://github.com/x/': The requested URL returned error: 408",
        # A bare 403 can be rate limiting: not proof that origin refused.
        "fatal: unable to access 'https://github.com/x/': The requested URL returned error: 403",
    ])
    def test_a_github_side_outage_serves_the_tag_on_the_server(self, tmp_path, ssh_says):
        ssh = self._script(tmp_path, "ssh", f"echo \"{ssh_says}\" >&2\nexit 255")
        result, head, tagged = self._server(tmp_path, "v0.0.1", "ssh://git@github.invalid/repo.git",
                                            extra_env={"GIT_SSH_COMMAND": ssh})
        self._served_from_disk(result, head, tagged)
        assert ssh_says in result.stderr      # git's own words reach the journal

    @pytest.mark.parametrize("origin_says", [
        "git@github.com: Permission denied (publickey).",
        "remote: Permission to x/y.git denied to someone.\nfatal: unable to access 'https://github.com/x/': The requested URL returned error: 403",
        "Received disconnect from 140.82.121.4 port 22:2: Too many authentication failures",
        "ERROR: Repository not found.",
        "fatal: unable to access 'https://github.com/x/': The requested URL returned error: 404",
        "fatal: unable to access 'https://github.com/x/': The requested URL returned error: 401",
        "Host key verification failed.",
        "remote: Invalid username or password.\nfatal: Authentication failed for 'https://github.com/x/'",
        "fatal: could not read Username for 'https://github.com': terminal prompts disabled",
        "fatal: could not read Password for 'https://user@github.com': terminal prompts disabled",
        "remote: Not Found\nfatal: repository 'https://github.com/x/y.git/' not found",
        "ERROR: Your account is suspended. Please check with your installation administrator.",
        "fatal: 'origin' does not appear to be a git repository",
        # A refusal that also mentions the connection closing is still a refusal.
        "git@github.com: Permission denied (publickey).\nConnection closed by 140.82.121.4 port 22",
    ])
    def test_a_no_from_origin_stops_the_start(self, tmp_path, origin_says):
        """Origin answered and refused: the server could otherwise serve a stale re-cut tag."""
        ssh = self._script(tmp_path, "ssh", f"echo \"{origin_says}\" >&2\nexit 255")
        result, _, _ = self._server(tmp_path, "v0.0.1", "ssh://git@github.invalid/repo.git",
                                    extra_env={"GIT_SSH_COMMAND": ssh})
        assert result.returncode == 1
        assert "origin refused the fetch" in result.stderr
        assert origin_says.splitlines()[0] in result.stderr

    @pytest.mark.parametrize("git_says", [
        "error: index-pack failed\nfatal: early EOF",                  # a transfer cut off
        "fatal: write error: No space left on device",                 # a fault on this server
        "Connection to github.com closed by remote host.",
        "error: RPC failed; curl 56 OpenSSL SSL_read: Connection reset by peer",
        "something no list foresaw",
    ])
    def test_any_failure_that_is_not_a_refusal_serves_the_tag_on_the_server(self, tmp_path, git_says):
        """Only a refusal stops the start; listing every way a fetch can fail does not work."""
        ssh = self._script(tmp_path, "ssh", f"echo \"{git_says}\" >&2\nexit 255")
        result, head, tagged = self._server(tmp_path, "v0.0.1", "ssh://git@github.invalid/repo.git",
                                            extra_env={"GIT_SSH_COMMAND": ssh})
        self._served_from_disk(result, head, tagged)
        assert "deploy-gate: git: " + git_says.splitlines()[0] in result.stderr

    @pytest.mark.parametrize("step", ["sync", "run"])
    def test_a_failing_uv_step_stops_the_start_with_a_fatal_line(self, tmp_path, step):
        """Without a FATAL line the runbook's journal search would find nothing."""
        origin, _ = self._origin(tmp_path)
        result, _, _ = self._server(tmp_path, "v0.0.1", str(origin), uv_fails_on=step)
        assert result.returncode == 1
        assert "FATAL deploy-gate:" in result.stderr and "deploy-gate: uv: broken" in result.stderr
        step_line = {"sync": "syncing the packages", "run": "reading the installed version"}[step]
        assert step_line in result.stderr          # the FATAL line names the step that failed
        assert "does not match package version" not in result.stderr   # it stopped at that step

    def test_offline_a_tag_that_needs_new_packages_stops_the_start_and_says_why(self, tmp_path):
        result, _, _ = self._server(tmp_path, "v0.0.1", self.UNREACHABLE, offline_sync_fails=True)
        assert result.returncode == 1
        assert "synced offline" in result.stderr and "may need packages this server does not have" in result.stderr
        calls = (tmp_path / "uv-calls").read_text().splitlines()
        assert not any(c.startswith("run") for c in calls)    # stopped at the sync, before the version check
        assert "deploy-gate: uv: no network for package x" in result.stderr

    @pytest.mark.parametrize("lock_path", [
        "refs/tags/v0.0.1.lock", "refs/heads/main.lock", "refs/remotes/origin/main.lock",
        "packed-refs.lock", "shallow.lock", "FETCH_HEAD.lock"])
    def test_a_lock_file_left_by_an_earlier_fetch_is_removed(self, tmp_path, lock_path):
        """A fetch killed mid-update leaves a lock that would fail every later fetch."""
        origin, recut = self._origin(tmp_path)

        def old_lock(repo):     # 90 seconds: past the one minute, early in systemd's retries
            lock = repo / ".git" / lock_path
            lock.parent.mkdir(parents=True, exist_ok=True)
            lock.write_text("")
            os.utime(lock, (time.time() - 90, time.time() - 90))
            # Real refs just as old must survive: only locks are removed.
            for ref in (repo / ".git" / "refs" / "tags" / "v0.0.1", repo / ".git" / "refs" / "heads" / "keep-me"):
                if not ref.exists():
                    ref.write_text((repo / ".git" / "refs" / "tags" / "v0.0.1").read_text())
                os.utime(ref, (time.time() - 90, time.time() - 90))

        result, head, _ = self._server(tmp_path, "v0.0.1", str(origin), before_gate=old_lock)
        assert result.returncode == 0, result.stderr
        assert not (tmp_path / "repo" / ".git" / lock_path).exists()
        assert (tmp_path / "repo" / ".git" / "refs" / "heads" / "keep-me").exists()
        assert "removed a leftover lock file" in result.stderr and head == recut
        assert "deploy-gate: git:" not in result.stderr          # nothing empty or stray logged

    def test_a_fresh_lock_file_is_left_and_the_tag_on_the_server_served(self, tmp_path):
        """A lock less than a minute old may belong to a running git: not touched. The fetch it
        blocks fails, which is not a refusal: the tag on the server is served, with git's words."""
        origin, _ = self._origin(tmp_path)
        lock = lambda repo: repo / ".git" / "refs" / "tags" / "v0.0.1.lock"   # noqa: E731
        result, head, tagged = self._server(tmp_path, "v0.0.1", str(origin),
                                            before_gate=lambda repo: lock(repo).write_text(""))
        self._served_from_disk(result, head, tagged)
        assert ".lock" in result.stderr and lock(tmp_path / "repo").exists()

    def test_a_lock_a_fetch_does_not_take_is_left_alone(self, tmp_path):
        """An operator's own git (say a `git gc`) holds other locks; only a fetch's are removed."""
        origin, _ = self._origin(tmp_path)

        def gc_lock(repo):
            lock = repo / ".git" / "gc.pid.lock"
            lock.write_text("")
            os.utime(lock, (time.time() - 600, time.time() - 600))

        result, _, _ = self._server(tmp_path, "v0.0.1", str(origin), before_gate=gc_lock)
        assert result.returncode == 0, result.stderr
        assert (tmp_path / "repo" / ".git" / "gc.pid.lock").exists()

    def test_a_stalled_connection_is_cut_off_and_serves_the_tag_on_the_server(self, tmp_path):
        ssh = self._script(tmp_path, "stall-ssh", "sleep 30")   # an ssh that never answers
        started = time.monotonic()
        result, head, tagged = self._server(
            tmp_path, "v0.0.1", "ssh://example.invalid/repo.git",
            extra_env={"GIT_SSH_COMMAND": ssh, "CRAFDAPI_FETCH_TIMEOUT": "1"})
        self._served_from_disk(result, head, tagged)
        assert time.monotonic() - started < 15, "the 1-second limit did not cut the stall off"
        assert "the fetch ran past 1 s" in result.stdout
        assert not re.search(r"deploy-gate: git: *$", result.stderr, re.M)   # no empty git lines

    def test_a_time_limit_setting_that_is_not_a_number_is_not_handed_to_timeout(self, tmp_path):
        """"soon" given to `timeout` would fail at once ("invalid time interval") and leave no
        limit at all; it must fall back to the default instead."""
        ssh = self._script(tmp_path, "refused-ssh", "echo 'Connection refused' >&2\nexit 255")
        result, head, tagged = self._server(tmp_path, "v0.0.1", "ssh://example.invalid/repo.git",
                                            extra_env={"GIT_SSH_COMMAND": ssh, "CRAFDAPI_FETCH_TIMEOUT": "soon"})
        self._served_from_disk(result, head, tagged)
        assert "invalid time interval" not in result.stderr
        assert "CRAFDAPI_FETCH_TIMEOUT=soon is not 1 to 90 seconds; using 60" in result.stderr
        assert "time limit 60 s" in result.stderr       # the value actually used

    @pytest.mark.parametrize("setting,used", [("0", 60), ("91", 60), ("90", 90), ("1", 1), (None, 60)])
    def test_the_time_limit_actually_used(self, tmp_path, setting, used):
        """0 would mean no limit at all for `timeout`; out-of-range values fall back to 60."""
        ssh = self._script(tmp_path, "refused-ssh", "echo 'Connection refused' >&2\nexit 255")
        env = {"GIT_SSH_COMMAND": ssh}
        if setting is not None:
            env["CRAFDAPI_FETCH_TIMEOUT"] = setting
        result, head, tagged = self._server(tmp_path, "v0.0.1", "ssh://example.invalid/repo.git", extra_env=env)
        self._served_from_disk(result, head, tagged)
        assert f"time limit {used} s" in result.stderr

    def test_a_huge_time_limit_setting_is_not_kept(self, tmp_path):
        """Twenty digits are too big for bash's comparison, which then lets the value through."""
        ssh = self._script(tmp_path, "refused-ssh", "echo 'Connection refused' >&2\nexit 255")
        result, head, tagged = self._server(tmp_path, "v0.0.1", "ssh://example.invalid/repo.git",
                                            extra_env={"GIT_SSH_COMMAND": ssh,
                                                       "CRAFDAPI_FETCH_TIMEOUT": "9" * 20})
        self._served_from_disk(result, head, tagged)
        assert "is not 1 to 90 seconds" in result.stderr

    def test_the_default_and_the_range_of_the_time_limit(self):
        """Read, not run: observing a 60-second limit, or 0 meaning "no limit", takes minutes."""
        assert 'CRAFDAPI_FETCH_TIMEOUT:-60' in _GATE
        assert '[ "$FETCH_SECONDS" -lt 1 ] || [ "$FETCH_SECONDS" -gt 90 ]' in _GATE
        # The package sync and version check have their own limits, and with the fetch's maximum
        # they fit systemd's 180-second start budget (read, not run).
        version = int(re.search(r"^VERSION_SECONDS=(\d+)$", _GATE, re.M)[1])
        assert "SYNC_SECONDS=$(( 170 - SECONDS - 5 - VERSION_SECONDS - 5 ))" in _GATE
        assert 'timeout -k 5 "$SYNC_SECONDS" uv sync' in _GATE
        assert 'timeout -k 5 "$VERSION_SECONDS" uv run' in _GATE
        assert (90 + 5) + (10 + 5) + (version + 5) <= 180     # the sync's floor still fits

    def test_git_never_waits_for_a_password(self):
        """Read, not run: a waiting prompt would pass for an outage (the tests' own environment
        already sets GIT_TERMINAL_PROMPT=0, so running cannot tell)."""
        assert re.search(r"^export GIT_TERMINAL_PROMPT=0$", _GATE, re.M) and "-o BatchMode=yes" in _GATE

    def test_a_repository_that_does_not_exist_stops_the_start(self, tmp_path):
        result, _, _ = self._server(tmp_path, "v0.0.1", str(tmp_path / "no-such-repo"))
        assert result.returncode == 1
        assert "origin refused the fetch" in result.stderr
        assert "does not appear to be a git repository" in result.stderr

    def test_the_ssh_wrapper_named_in_git_ssh_is_kept(self, tmp_path):
        used = tmp_path / "wrapper-used"
        ssh = self._script(tmp_path, "wrapper-ssh", f"touch {used}\necho 'Connection refused' >&2\nexit 255")
        self._served_from_disk(*self._server(tmp_path, "v0.0.1", "ssh://git@github.invalid/repo.git",
                                             extra_env={"GIT_SSH": ssh}))
        assert used.exists()

    def test_the_deploy_key_named_in_git_config_is_kept(self, tmp_path):
        """`core.sshCommand` may name the deploy key; the gate's own ssh limits must not
        override it."""
        used = tmp_path / "configured-ssh-used"
        ssh = self._script(tmp_path, "configured-ssh", f"touch {used}\necho 'Connection refused' >&2\nexit 255")
        self._served_from_disk(*self._server(tmp_path, "v0.0.1", "ssh://git@github.invalid/repo.git",
                                             git_config={"core.sshCommand": ssh}))
        assert used.exists()

    def test_a_tag_the_server_does_not_have_is_still_refused(self, tmp_path):
        result, _, _ = self._server(tmp_path, "v9.9.9", self.UNREACHABLE)
        assert result.returncode == 1
        assert "could not fetch tags from origin" in result.stderr
        assert "tag not found on this server, and origin could not be checked" in result.stderr

    def test_the_version_check_still_runs_without_origin(self, tmp_path):
        """And says the likely cause: a tag re-made on GitHub while it could not be reached."""
        result, _, _ = self._server(tmp_path, "v0.0.1", self.UNREACHABLE, version="0.0.2")
        assert result.returncode == 1 and "does not match package version" in result.stderr
        fatal = [line for line in result.stderr.splitlines() if "does not match package version" in line]
        assert fatal and "origin NOT checked" in fatal[0]       # the FATAL line itself says so
        assert "restart once the fetch works" in result.stderr

    def test_a_tag_that_cannot_be_checked_out_stops_the_start(self, tmp_path):
        """A leftover index.lock (not one a fetch takes) blocks the checkout."""
        result, _, _ = self._server(tmp_path, "v0.0.1", self.UNREACHABLE,
                                    before_gate=lambda repo: (repo / ".git" / "index.lock").write_text(""))
        assert result.returncode == 1 and "could not check out v0.0.1" in result.stderr
        assert "deploy-gate: git: " in result.stderr and "index.lock" in result.stderr   # git's words
        assert "serving tag" not in result.stdout

    def test_a_tag_re_cut_on_origin_replaces_the_servers_copy(self, tmp_path):
        """--force: when origin can be reached, the server converges on origin's tag (2026-08-15)."""
        origin, recut = self._origin(tmp_path)
        result, head, stale = self._server(tmp_path, "v0.0.1", str(origin))
        assert result.returncode == 0, result.stderr
        assert head == recut and head != stale and "origin checked" in result.stdout
        calls = (tmp_path / "uv-calls").read_text().splitlines()
        assert calls and not any("--offline" in c for c in calls)   # online when origin answered
