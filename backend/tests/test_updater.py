"""Update status, safety checks, and portable Git/Node lookup."""

import subprocess
from pathlib import Path

import pytest

from chirpdeck import __version__
from chirpdeck import updater
from chirpdeck.paths import repo_root
from chirpdeck import tools_path


class Cmd:
    def __init__(self, code=0, out="", err=""):
        self.returncode = code
        self.stdout = out
        self.stderr = err


class GitWorld:
    def __init__(self):
        self.local = "a" * 40
        self.remote = "b" * 40
        self.dirty = ""
        self.tracked = ""
        self.ignored = True
        self.work_tree = True
        self.fetch_code = 0
        self.ancestor_local = True
        self.ancestor_remote = False
        self.count = 2
        self.incoming = [
            ("b" * 40, "bbbbbbb", "Add the update button"),
            ("c" * 40, "ccccccc", "Remember portable tools"),
        ]
        self.calls = []
        self.diff = "backend/chirpdeck/main.py\n"
        self.pull_code = 0
        self.build_code = 0
        self.pip_code = 0
        self.npm_code = 0

    def run(self, program, args, cwd=None, timeout=None):
        self.calls.append((program, list(args)))
        if program == "pip":
            return Cmd(self.pip_code, "", "" if self.pip_code == 0 else "pip failed")
        if program == "npm" and list(args)[:1] == ["install"]:
            return Cmd(self.npm_code, "", "" if self.npm_code == 0 else "npm failed")
        if program == "npm":
            return Cmd(self.build_code, "", "" if self.build_code == 0 else "build failed")
        if program != "git":
            return Cmd(0, "")
        if args[:3] == ["rev-parse", "--is-inside-work-tree"]:
            if not self.work_tree:
                return Cmd(128, "", "not a git repository")
            return Cmd(0, "true\n")
        if args == ["rev-parse", "HEAD"]:
            return Cmd(0, self.local + "\n")
        if args[:2] == ["rev-parse", "--short"]:
            token = args[-1]
            source = self.local if token == "HEAD" else token
            return Cmd(0, source[:7] + "\n")
        if args == ["rev-parse", "origin/main"]:
            return Cmd(0, self.remote + "\n")
        if args[:3] == ["fetch", "origin", "main"]:
            return Cmd(self.fetch_code, "", "" if self.fetch_code == 0 else "network down")
        if args[:2] == ["merge-base", "--is-ancestor"]:
            older, newer = args[2], args[3]
            if older == self.local and newer == self.remote:
                return Cmd(0 if self.ancestor_local else 1)
            if older == self.remote and newer == self.local:
                return Cmd(0 if self.ancestor_remote else 1)
            return Cmd(1)
        if args[:2] == ["rev-list", "--count"]:
            return Cmd(0, f"{self.count}\n")
        if args[:1] == ["log"] and args[1].startswith("--pretty=format:"):
            lines = "\n".join(f"{full}\x1f{short}\x1f{message}" for full, short, message in self.incoming)
            return Cmd(0, lines + ("\n" if lines else ""))
        if args[:3] == ["log", "-1", "--pretty=%s"]:
            return Cmd(0, "Latest summary\n")
        if args[:2] == ["status", "--porcelain"]:
            return Cmd(0, self.dirty)
        if args[:2] == ["ls-files", "--"]:
            return Cmd(0, self.tracked)
        if args[:2] == ["check-ignore", "-q"]:
            return Cmd(0 if self.ignored else 1)
        if args[:1] == ["pull"]:
            if self.pull_code == 0:
                self.local = self.remote
            return Cmd(self.pull_code, "", "" if self.pull_code == 0 else "not fast-forward")
        if args[:2] == ["diff", "--name-only"]:
            return Cmd(0, self.diff)
        return Cmd(0, "")

    def git_commands(self):
        return [args for program, args in self.calls if program == "git"]


@pytest.fixture(autouse=True)
def isolated_updater(monkeypatch):
    updater.reset_state()
    monkeypatch.setattr(updater, "http_get", lambda url, timeout=12: (0, None))
    yield
    updater.reset_state()


def _bind(monkeypatch, world: GitWorld):
    monkeypatch.setattr(updater, "find_tool", lambda name, env=None: "/usr/bin/git" if name == "git" else None)
    monkeypatch.setattr(updater, "run_command", world.run)


def test_version_is_0_10_1():
    assert __version__ == "0.10.1"


def test_no_git_is_a_friendly_state(monkeypatch):
    monkeypatch.setattr(updater, "find_tool", lambda name, env=None: None)
    body = updater.collect_status()
    assert body["state"] == "no_git"
    assert body["update_available"] is False
    assert body["can_update"] is False
    assert "Git isn't available" in body["message"]
    assert body["version"] == "0.10.1"


def test_not_a_checkout_is_a_friendly_state(monkeypatch):
    world = GitWorld()
    world.work_tree = False
    _bind(monkeypatch, world)
    body = updater.collect_status()
    assert body["state"] == "not_a_checkout"
    assert body["update_available"] is False
    assert "wasn't installed with git" in body["message"]
    assert not any(args[:1] == ["fetch"] for args in world.git_commands())


def test_up_to_date(monkeypatch):
    world = GitWorld()
    world.remote = world.local
    _bind(monkeypatch, world)
    body = updater.collect_status()
    assert body["state"] == "up_to_date"
    assert body["update_available"] is False
    assert body["can_update"] is False
    assert body["commits_behind"] == 0
    assert body["message"] == "You're up to date (v0.10.1)."
    assert body["current_commit"]["hash"] == world.local
    assert body["current_commit"]["short"] == world.local[:7]


def test_update_available_lists_incoming_commits(monkeypatch):
    world = GitWorld()
    _bind(monkeypatch, world)
    body = updater.collect_status()
    assert body["state"] == "update_available"
    assert body["update_available"] is True
    assert body["can_update"] is True
    assert body["commits_behind"] == 2
    assert [item["message"] for item in body["incoming"]] == [
        "Add the update button",
        "Remember portable tools",
    ]
    assert "2 new changes" in body["message"]
    assert body["latest_commit"]["hash"] == world.remote


def test_local_program_edits_block_the_button(monkeypatch):
    world = GitWorld()
    world.dirty = " M backend/chirpdeck/main.py\n"
    _bind(monkeypatch, world)
    body = updater.collect_status()
    assert body["update_available"] is True
    assert body["local_changes"] is True
    assert body["can_update"] is False
    assert "program files" in body["message"]


def test_diverged_history_is_not_updated(monkeypatch):
    world = GitWorld()
    world.ancestor_local = False
    world.ancestor_remote = False
    _bind(monkeypatch, world)
    body = updater.collect_status()
    assert body["state"] == "diverged"
    assert body["update_available"] is False
    assert body["can_update"] is False
    assert "different directions" in body["message"]


def test_offline_keeps_the_local_version(monkeypatch):
    world = GitWorld()
    world.fetch_code = 1
    _bind(monkeypatch, world)
    body = updater.collect_status()
    assert body["state"] == "offline"
    assert body["update_available"] is False
    assert body["can_update"] is False
    assert body["current_commit"]["short"] == world.local[:7]
    assert "Couldn't reach GitHub" in body["message"]
    assert "traceback" not in body["message"].lower()


def test_github_compare_is_used_when_fetch_fails(monkeypatch):
    world = GitWorld()
    world.fetch_code = 1
    _bind(monkeypatch, world)

    def http_get(url, timeout=12):
        if "/compare/" in url:
            return 200, {
                "status": "ahead",
                "ahead_by": 1,
                "commits": [
                    {"sha": "d" * 40, "commit": {"message": "Ship the update button\n\nMore detail."}},
                ],
            }
        if url.endswith("/releases/latest"):
            return 200, {"tag_name": "v0.10.0", "name": "ChirpDeck 0.10.0"}
        return 0, None

    monkeypatch.setattr(updater, "http_get", http_get)
    body = updater.collect_status()
    assert body["state"] == "update_available"
    assert body["commits_behind"] == 1
    assert body["incoming"][0]["message"] == "Ship the update button"
    assert body["latest_release"]["tag"] == "v0.10.0"
    assert body["latest_release"]["version"] == "0.10.0"
    assert body["can_update"] is True


def test_status_cache_and_force(monkeypatch):
    world = GitWorld()
    world.remote = world.local
    _bind(monkeypatch, world)
    first = updater.update_status()
    calls_after_first = len(world.calls)
    second = updater.update_status()
    assert second["cached"] is True
    assert len(world.calls) == calls_after_first
    assert first["cached"] is False
    forced = updater.update_status(force=True)
    assert forced["cached"] is False
    assert len(world.calls) > calls_after_first


def test_guard_refuses_tracked_edits(monkeypatch):
    world = GitWorld()
    world.dirty = " M README.md\n"
    _bind(monkeypatch, world)
    result = updater.guard_apply()
    assert result["ok"] is False
    assert result["code"] == "local_changes"
    assert "program files" in result["message"]


def test_guard_refuses_when_data_is_tracked(monkeypatch):
    world = GitWorld()
    world.tracked = "data/session.json\n"
    _bind(monkeypatch, world)
    result = updater.guard_apply()
    assert result["ok"] is False
    assert result["code"] == "data_unsafe"
    assert "channels" in result["message"].lower()


def test_guard_refuses_when_data_is_not_ignored(monkeypatch):
    world = GitWorld()
    world.ignored = False
    _bind(monkeypatch, world)
    result = updater.guard_apply()
    assert result["ok"] is False
    assert result["code"] == "data_unsafe"


def test_second_update_is_refused_while_one_is_running():
    updater._progress["running"] = True
    result = updater.apply_update()
    assert result["ok"] is False
    assert result["code"] == "busy"
    assert "already running" in result["message"]


def test_apply_copies_data_pulls_fast_forward_and_rebuilds(tmp_path):
    world = GitWorld()
    data = tmp_path / "data"
    data.mkdir()
    (data / "session.json").write_text('{"channels":["kept"]}', encoding="utf-8")
    backups = tmp_path / "update-backups"
    result = updater.perform_apply(world.run, on_log=lambda phase, label: None, root=tmp_path, data=data, backup_root=backups)
    assert result["ok"] is True
    assert result["restart"] is True
    assert (data / "session.json").read_text(encoding="utf-8") == '{"channels":["kept"]}'
    copies = list(backups.glob("data-*"))
    assert len(copies) == 1
    assert (copies[0] / "session.json").read_text(encoding="utf-8") == '{"channels":["kept"]}'
    pulls = [args for args in world.git_commands() if args[:1] == ["pull"]]
    assert pulls == [["pull", "--ff-only", "origin", "main"]]
    flat = " ".join(" ".join(args) for args in world.git_commands())
    assert "clean" not in flat
    assert "reset" not in flat
    programs = [program for program, _args in world.calls]
    assert programs.count("pip") == 0
    assert ["install"] not in [args for program, args in world.calls if program == "npm"]
    assert any(program == "npm" and args == ["run", "build"] for program, args in world.calls)


def test_apply_reinstalls_only_changed_dependency_files(tmp_path):
    world = GitWorld()
    world.diff = "backend/requirements.txt\nfrontend/package-lock.json\n"
    data = tmp_path / "data"
    data.mkdir()
    result = updater.perform_apply(world.run, on_log=lambda phase, label: None, root=tmp_path, data=data, backup_root=tmp_path / "update-backups")
    assert result["ok"] is True
    assert any(program == "pip" and "backend/requirements.txt" in args for program, args in world.calls)
    assert any(program == "npm" and args == ["install"] for program, args in world.calls)
    assert any(program == "npm" and args == ["run", "build"] for program, args in world.calls)


def test_apply_refuses_program_edits_without_pulling(tmp_path):
    world = GitWorld()
    world.dirty = " M backend/chirpdeck/updater.py\n"
    data = tmp_path / "data"
    data.mkdir()
    (data / "keep.txt").write_text("safe", encoding="utf-8")
    result = updater.perform_apply(world.run, on_log=lambda phase, label: None, root=tmp_path, data=data, backup_root=tmp_path / "update-backups")
    assert result["ok"] is False
    assert "program files" in result["message"]
    assert not any(args[:1] == ["pull"] for args in world.git_commands())
    assert (data / "keep.txt").read_text(encoding="utf-8") == "safe"
    assert list((tmp_path / "update-backups").glob("data-*")) == []


def test_dry_run_worker_does_not_touch_git(monkeypatch):
    calls = []
    monkeypatch.setattr(updater, "run_command", lambda *args, **kwargs: calls.append(args))
    updater._apply_worker()
    assert calls == []
    progress = updater.update_progress()
    assert progress["done"] is True
    assert progress["restarting"] is False


def test_routes_report_version_and_refusal(client, monkeypatch):
    monkeypatch.setattr(
        updater,
        "update_status",
        lambda force=False: {"ok": True, "version": "0.10.0", "cached": False, "forced": force, "message": "You're up to date (v0.10.0)."},
    )
    status = client.get("/api/update/status")
    assert status.status_code == 200
    assert status.json()["version"] == "0.10.0"
    forced = client.get("/api/update/status", params={"force": "1"})
    assert forced.json()["forced"] is True

    monkeypatch.setattr(
        updater,
        "apply_update",
        lambda: {"ok": False, "code": "local_changes", "message": "ChirpDeck sees edits in its program files."},
    )
    refused = client.post("/api/update/apply")
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "local_changes"
    assert "program files" in refused.json()["detail"]["message"]

    progress = client.get("/api/update/progress")
    assert progress.status_code == 200
    assert progress.json()["running"] is False

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["version"] == "0.10.1"
    assert health.json()["ok"] is True
    assert "commit" in health.json()
    assert isinstance(health.json()["pid"], int)


def test_saved_channel_folder_is_gitignored():
    text = (repo_root() / ".gitignore").read_text(encoding="utf-8")
    assert "data/" in text
    assert "update-backups/" in text
    git = tools_path.find_tool("git")
    if not git:
        pytest.skip("git is not installed")
    root = repo_root()
    tracked = subprocess.run([git, "ls-files", "--", "data"], cwd=root, capture_output=True, text=True, check=False)
    assert tracked.stdout.strip() == ""
    ignored = subprocess.run([git, "check-ignore", "-q", "data/"], cwd=root, check=False)
    assert ignored.returncode == 0
    spare = subprocess.run([git, "check-ignore", "-q", "update-backups/"], cwd=root, check=False)
    assert spare.returncode == 0


def _touch(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n", encoding="utf-8")
    path.chmod(0o755)


def test_portable_tools_prefer_wrapper_git_and_versioned_node(tmp_path, monkeypatch):
    root = tmp_path / "chirpdeck-tools"
    git = root / "usr" / "bin" / "git"
    core = root / "usr" / "libexec" / "git-core" / "git"
    node = root / "node-v22.14.0-linux-x64" / "bin" / "node"
    npm = node.parent / "npm"
    python = root / "py" / "bin" / "python3"
    mingw = root / "PortableGit" / "mingw64" / "bin" / "git.exe"
    cmd_git = root / "PortableGit" / "cmd" / "git.exe"
    for path in (git, core, node, npm, python, mingw, cmd_git):
        _touch(path)
    (core.parent).mkdir(parents=True, exist_ok=True)

    chosen_git = tools_path.choose(tools_path.iter_named(root, {"git", "git.exe"}), "git")
    assert chosen_git == cmd_git
    assert tools_path.git_score(git) > tools_path.git_score(core)
    assert tools_path.git_exec_path(git) == core.parent

    monkeypatch.setenv("CHIRPDECK_TOOLS", str(root))
    empty = tmp_path / "empty-path"
    empty.mkdir()
    env = {"PATH": str(empty)}
    dirs = tools_path.directories_to_prepend(env)
    assert str(cmd_git.parent.resolve()) in dirs
    assert str(node.parent.resolve()) in dirs
    assert str(python.parent.resolve()) in dirs
    found = tools_path.find_tool("git", env)
    assert found is not None
    assert found.replace("\\", "/").endswith("/cmd/git.exe")
    node_found = tools_path.find_tool("node", env)
    assert node_found is not None
    assert "node-v22.14.0-linux-x64" in node_found.replace("\\", "/")


def test_ubuntu_portable_git_exec_path_uses_usr_lib_git_core(tmp_path, monkeypatch):
    """Debian/Ubuntu unpacked git keeps git-remote-https in usr/lib/git-core."""

    root = tmp_path / "chirpdeck-tools"
    git = root / "usr" / "bin" / "git"
    https = root / "usr" / "lib" / "git-core" / "git-remote-https"
    # Another layout that also has the https helper must not win.
    decoy = root / "usr" / "libexec" / "git-core" / "git-remote-https"
    _touch(git)
    _touch(https)
    _touch(decoy)

    assert tools_path.git_exec_path(git).resolve() == https.parent.resolve()

    monkeypatch.setenv("CHIRPDECK_TOOLS", str(root))
    empty = tmp_path / "empty-path"
    empty.mkdir()
    env = tools_path.enrich_env({"PATH": str(empty)})
    assert "GIT_EXEC_PATH" in env
    assert Path(env["GIT_EXEC_PATH"]).resolve() == https.parent.resolve()

    outside = tmp_path / "deep" / "a" / "b" / "c" / "d" / "bin" / "git"
    _touch(outside)
    lone = tmp_path / "only-tools"
    lone_https = lone / "usr" / "lib" / "git-core" / "git-remote-https"
    _touch(lone_https)
    monkeypatch.setenv("CHIRPDECK_TOOLS", str(lone))
    assert tools_path.git_exec_path(outside).resolve() == lone_https.parent.resolve()


def test_portable_lookup_leaves_path_alone_when_tools_exist(tmp_path, monkeypatch):
    root = tmp_path / "chirpdeck-tools"
    _touch(root / "usr" / "bin" / "git")
    _touch(root / "node-v22.1.0" / "bin" / "node")
    _touch(root / "node-v22.1.0" / "bin" / "npm")
    system = tmp_path / "system"
    _touch(system / "git")
    _touch(system / "node")
    _touch(system / "npm")
    _touch(system / "python3")
    monkeypatch.setenv("CHIRPDECK_TOOLS", str(root))
    dirs = tools_path.directories_to_prepend({"PATH": str(system)})
    assert dirs == []
