"""`machine/setup.py` makes a machine one grading machine: the labels it
measures, the same table bootstrap's dev runner carries; the wall on the
throwaway user's uid alone; the server's name pinned; the daemon's and the
runner's settings and units; the cache's cap and what is left of the disk;
the cgroup option that keeps a box's memory kill off its step. It refuses
what it is given wrong before anything changes, asks for the token once,
sets a machine up closed, the runner disabled first and enabled only once
the self-test passes, and keeps only the exec image, with what each runs
stubbed.
"""

from __future__ import annotations

import importlib.util
import json
import os
import pwd
import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "machine" / "setup.py"
EXEC = "ghcr.io/uniconhq/primitive-exec@sha256:" + "e" * 64
SERVER = "https://forge.example.org"
UUID = "4f2c1e8a-9b3d-4c5e-8f7a-1b2c3d4e5f60"
CGROUP_LINE = (
    "35 24 0:30 / /sys/fs/cgroup rw,nosuid,nodev,noexec,relatime shared:9 "
    "- cgroup2 cgroup2 rw,nsdelegate,memory_recursiveprot"
)


@pytest.fixture(scope="module")
def machine() -> ModuleType:
    spec = importlib.util.spec_from_file_location("machine_setup", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["machine_setup"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def with_exec(machine: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(machine, "EXEC_IMAGE", EXEC)


def told(machine: ModuleType, **changed: str) -> Any:
    given = {"server": SERVER, "uuid": UUID, "owner": "org-7", **changed}
    return machine.Told(**given)


def test_a_machine_says_at_least_each_amount_it_has(machine: ModuleType) -> None:
    assert machine.label_names(machine.Spec(2900, 2, 3), "ours") == [
        "mem-1gb",
        "mem-2gb",
        "cores-1",
        "cores-2",
        "disk-1gb",
        "disk-2gb",
        "disk-3gb",
        "ours",
        "spec-mem2900mb-cores2-disk3gb",
    ]


def test_the_exec_image_is_one_line_for_the_platform_to_fill() -> None:
    lines = SCRIPT.read_text().splitlines()

    assert [line for line in lines if line.startswith("EXEC_IMAGE")] == [
        'EXEC_IMAGE = ""'
    ]


@pytest.mark.parametrize(
    ("changed", "refusal"),
    [
        ({"server": "forge.example.org"}, "not an http"),
        ({"server": "ftp://forge.example.org"}, "not an http"),
        ({"uuid": "runner-1"}, "not a uuid"),
        ({"owner": "org 7"}, "not a label"),
        ({"owner": "-org"}, "not a label"),
    ],
)
def test_what_it_is_given_wrong_is_refused(
    machine: ModuleType, with_exec: None, changed: dict[str, str], refusal: str
) -> None:
    with pytest.raises(machine.MachineError, match=refusal):
        told(machine, **changed).check()


def test_a_copy_that_names_no_exec_image_is_refused(machine: ModuleType) -> None:
    with pytest.raises(machine.MachineError, match="names no exec image"):
        told(machine).check()


def test_the_server_is_reached_at_its_pinned_address_and_port(
    machine: ModuleType,
) -> None:
    pinned = told(machine, address="203.0.113.12")

    assert pinned.host == "forge.example.org"
    assert pinned.target == machine.Target("203.0.113.12", 443)
    plain = told(machine, server="http://forge.example.org:3000/", address="::1")
    assert str(plain.target) == "[::1]:3000"
    assert plain.target.family == "ip6"


def test_the_wall_holds_the_throwaway_users_traffic_alone(machine: ModuleType) -> None:
    table = machine.wall_table(1001, [machine.Target("203.0.113.12", 443)])

    assert table.splitlines()[:3] == [
        "table inet unicon-wall",
        "delete table inet unicon-wall",
        "table inet unicon-wall {",
    ]
    assert "    meta skuid != 1001 accept" in table
    assert "    ip daddr 203.0.113.12 tcp dport 443 accept" in table
    # Everything else of the user's is refused, after the allowed one.
    lines = table.splitlines()
    assert lines.index("    reject") > max(
        i for i, line in enumerate(lines) if "accept" in line
    )


def test_the_pinned_names_replace_their_own_block_and_nothing_else(
    machine: ModuleType,
) -> None:
    first = machine.pinned_hosts(
        "127.0.0.1 localhost\n", {"forge.example.org": "203.0.113.12"}
    )
    again = machine.pinned_hosts(first, {"forge.example.org": "203.0.113.13"})

    assert again == (
        "127.0.0.1 localhost\n"
        "\n"
        "# unicon machine names: begin\n"
        "203.0.113.13 forge.example.org\n"
        "# unicon machine names: end\n"
    )
    assert machine.pinned_hosts(again, {"forge.example.org": "203.0.113.13"}) == again


def test_the_daemon_asks_nowhere_and_bounds_each_containers_log(
    machine: ModuleType,
) -> None:
    assert json.loads(machine.daemon_json(1001)) == {
        "dns": ["192.0.2.1"],
        "log-driver": "json-file",
        "log-opts": {"max-size": "10m", "max-file": "2"},
        "exec-root": "/run/user/1001/unicon-docker/exec",
        "pidfile": "/run/user/1001/unicon-docker/docker.pid",
        "group": "root",
        "hosts": [
            "unix:///run/user/1001/unicon-docker/docker.sock",
            "unix:///run/unicon-docker/docker.sock",
        ],
    }
    unit = machine.daemon_unit()
    assert "--config-file %h/.config/docker/daemon.json\n" in unit
    assert "Delegate=yes\n" in unit and "Type=notify\n" in unit


def test_the_runner_connects_as_its_runner_with_labels_naming_exec(
    machine: ModuleType, with_exec: None
) -> None:
    pinned = told(machine, address="203.0.113.12")
    spec = machine.Spec(2900, 2, 3)

    document = json.loads(machine.runner_config(pinned, "the-token", spec, 2**33))

    assert document["server"] == {
        "connections": {
            "forgejo": {
                "url": SERVER,
                "uuid": UUID,
                "token": "the-token",
                "labels": [
                    f"{name}:docker://{EXEC}"
                    for name in machine.label_names(spec, "org-7")
                ],
            }
        }
    }
    assert document["runner"]["capacity"] == 1
    assert document["runner"]["envs"] == {
        "UNICON_BOX_USERS": "10000-10099",
        "UNICON_CACHE_CAP_BYTES": str(2**33),
    }
    container = document["container"]
    assert container["privileged"] is True
    assert container["valid_volumes"] == ["unicon-cache"]
    # A job's lookups go nowhere, so it finds the server by its pinned address.
    assert container["options"] == "--add-host=forge.example.org:203.0.113.12"


def test_the_token_is_kept_only_for_the_same_runner(
    machine: ModuleType, with_exec: None
) -> None:
    config = machine.runner_config(
        told(machine, address="203.0.113.12"), "the-token", machine.Spec(2048, 1, 1), 1
    )

    assert machine.kept_token(config, told(machine)) == "the-token"
    other = told(machine, uuid="00000000-0000-4000-8000-000000000000")
    assert machine.kept_token(config, other) is None


def test_the_cache_is_capped_at_a_quarter_and_jobs_get_the_rest(
    machine: ModuleType,
) -> None:
    """Of 100 GiB, the cache may fill 25; with 60 free and 5 already in the
    cache, jobs get 60 + 5 - 25 - 10 for the system."""
    assert machine.cache_cap(100 * 2**30) == 25 * 2**30
    spec = machine.measured(65536, 8, 60 * 2**30, 100 * 2**30, 5 * 2**30)
    assert spec == machine.Spec(64512, 8, 30)
    assert machine.measured(4096, 2, 2**30, 100 * 2**30, 0).disk_gb == 0


def test_cpus_are_read_as_the_kernel_lists_them(machine: ModuleType) -> None:
    assert machine.read_cpu_list("0-3,6\n") == [0, 1, 2, 3, 6]


def test_the_runner_runs_as_its_own_user_only_behind_the_wall(
    machine: ModuleType,
) -> None:
    unit = machine.runner_unit(1001)

    assert "User=unicon-runner\n" in unit
    assert "SupplementaryGroups=unicon-grader\n" in unit
    assert "Requires=unicon-wall.service unicon-cgroup.service\n" in unit
    assert "ExecStartPre=+/usr/sbin/nft list table inet unicon-wall\n" in unit
    assert "Environment=DOCKER_HOST=unix:///run/unicon-docker/docker.sock\n" in unit
    assert (
        "ExecStart=/usr/local/bin/forgejo-runner daemon "
        "--config /var/lib/unicon-runner/config.yml\n"
    ) in unit
    assert "NoNewPrivileges=yes\n" in unit and "ProtectSystem=strict\n" in unit


def test_the_slice_of_every_container_leaves_the_system_its_memory(
    machine: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert machine.slice_drop_in(65536) == (
        f"[Slice]\nMemoryMax={(65536 - 1024) * 2**20}\nMemorySwapMax=0\n"
    )
    monkeypatch.setattr(machine, "memory_total", lambda: 2**36)
    monkeypatch.setattr(machine, "CGROUP", tmp_path)
    held = tmp_path / "user.slice" / "user-1001.slice" / "memory.max"
    held.parent.mkdir(parents=True)
    held.write_text(f"{machine.slice_memory(65536)}\n")
    report = machine.Report()

    machine.check_slice(SimpleNamespace(pw_uid=1001), report)
    assert report.failed == []
    held.write_text("max\n")
    machine.check_slice(SimpleNamespace(pw_uid=1001), report)
    assert report.failed[-1].startswith("the throwaway user's slice is capped at")


def test_the_wall_loads_after_what_flushes_the_rules_and_stops_with_its_unit(
    machine: ModuleType,
) -> None:
    unit = machine.wall_unit(1001)

    assert "Before=network-pre.target user@1001.service\n" in unit
    assert "After=nftables.service\n" in unit
    assert "ExecStop=-/usr/sbin/nft delete table inet unicon-wall\n" in unit
    assert "PartOf=nftables.service\n" in unit
    assert "ReloadPropagatedFrom=nftables.service\n" in unit
    assert "ExecReload=/usr/sbin/nft -f /etc/unicon/wall.nft\n" in unit


def test_a_remount_for_local_memory_events_keeps_the_hierarchys_options(
    machine: ModuleType,
) -> None:
    mountinfo = "24 30 0:22 / /sys rw,nosuid shared:7 - sysfs sysfs rw\n" + (
        CGROUP_LINE + "\n"
    )

    options = machine.cgroup_options(mountinfo)

    assert options == (
        "nosuid,nodev,noexec,relatime,nsdelegate,memory_recursiveprot,"
        "memory_localevents"
    )
    assert (
        machine.cgroup_options(mountinfo.replace("prot\n", "prot,memory_localevents\n"))
        == options
    )
    unit = machine.cgroup_unit(1001, options)
    assert f"ExecStart=/usr/bin/mount -o remount,{options} /sys/fs/cgroup\n" in unit
    assert "Before=user@1001.service\n" in unit
    assert machine.remounted_with(unit) == options.split(",")
    with pytest.raises(machine.MachineError, match="not a cgroup2 hierarchy"):
        machine.cgroup_options(mountinfo.splitlines()[0])


@pytest.mark.parametrize(
    ("mountinfo", "taken"),
    [
        (CGROUP_LINE + ",memory_localevents\n", True),
        (CGROUP_LINE.replace("nsdelegate", "memory_localevents,nsdelegate"), True),
        (CGROUP_LINE + "\n", False),
        # The option on another cgroup2 mount, or in a path, is not taken.
        (
            CGROUP_LINE + "\n40 24 0:40 / /run/memory_localevents rw - cgroup2 cgroup2 "
            "rw,memory_localevents\n",
            False,
        ),
    ],
)
def test_the_remount_is_checked_on_the_hierarchys_own_line(
    machine: ModuleType, tmp_path: Path, mountinfo: str, taken: bool
) -> None:
    unit = machine.cgroup_unit(1001, "nsdelegate,memory_localevents")
    post = next(line for line in unit.splitlines() if line.startswith("ExecStartPost="))
    pattern = post.split("'")[1].replace("$$", "$")
    (tmp_path / "mountinfo").write_text(mountinfo)

    found = subprocess.run(["grep", "-Eq", pattern, str(tmp_path / "mountinfo")])

    assert (found.returncode == 0) is taken


def test_the_self_test_names_each_option_the_remount_lost(
    machine: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    unit = tmp_path / "unicon-cgroup.service"
    unit.write_text(machine.cgroup_unit(1001, "nosuid,nodev,nsdelegate"))
    monkeypatch.setattr(machine, "CGROUP_UNIT", unit)
    monkeypatch.setattr(machine, "docker", lambda *_, **__: "false")
    monkeypatch.setattr(
        machine,
        "docker_done",
        lambda *_, **__: subprocess.CompletedProcess([], 0, "1\n", ""),
    )
    mountinfo = tmp_path / "mountinfo"
    mountinfo.write_text(
        "35 24 0:30 / /sys/fs/cgroup rw,nosuid shared:9 - cgroup2 cgroup2 rw\n"
    )
    monkeypatch.setattr(machine, "MOUNTINFO", mountinfo)

    machine.check_kills(machine.Report())

    printed = capsys.readouterr().out
    assert "FAIL /sys/fs/cgroup kept every option it was remounted with" in printed
    assert "(lost nodev,nsdelegate)" in printed


def test_a_system_other_than_ubuntu_24_04_is_warned_of(machine: ModuleType) -> None:
    assert machine.system_warning('ID=ubuntu\nVERSION_ID="24.04"\n') is None
    assert "this is debian 13, not Ubuntu 24.04" in machine.system_warning(
        'ID=debian\nVERSION_ID="13"\n'
    )


def test_a_file_is_written_new_with_its_mode_from_the_start(
    machine: ModuleType, tmp_path: Path
) -> None:
    elsewhere = tmp_path / "elsewhere"
    elsewhere.write_text("kept")
    path = tmp_path / "config.yml"
    # A link left where the new file is made is replaced, not followed.
    (tmp_path / "config.yml.new").symlink_to(elsewhere)

    machine.write(path, "TOKEN=x\n", mode=0o600)

    assert path.read_text() == "TOKEN=x\n"
    assert path.stat().st_mode & 0o777 == 0o600
    assert elsewhere.read_text() == "kept"
    assert not (tmp_path / "config.yml.new").exists()


@pytest.mark.parametrize(
    ("control", "seen", "said", "held"),
    [
        ("connected", "ECONNREFUSED", "ok  ", True),
        ("connected", "TimeoutError", "ok  ", True),
        ("connected", "connected", "FAIL", False),
        ("ETIMEDOUT", "ECONNREFUSED", "--  ", True),
        ("connected", "ENETUNREACH", "--  ", True),
        ("answered", "gaierror", "ok  ", True),
    ],
)
def test_a_target_is_held_got_through_or_not_tested(
    machine: ModuleType,
    capsys: pytest.CaptureFixture[str],
    control: str,
    seen: str,
    said: str,
    held: bool,
) -> None:
    report = machine.Report()

    assert machine.held_at(report, "the outside", control, seen, "a step") is held

    assert capsys.readouterr().out.startswith(said)
    assert report.failed == ([] if held else ["the outside"])


def test_a_user_who_can_log_in_is_taken(machine: ModuleType) -> None:
    person = pwd.getpwuid(os.getuid())

    assert machine.taken(person.pw_name, Path(person.pw_dir), system=False)


@pytest.mark.parametrize(
    ("uid", "home", "system", "taken"),
    [
        # The resolver's: cannot log in, but its home is not the one given.
        (991, "/run/systemd", True, True),
        # A system user whose home happens to be the throwaway user's.
        (991, "/home/unicon-grader", False, True),
        (0, "/home/unicon-grader", False, True),
        (1001, "/home/unicon-grader", False, False),
        (998, "/var/lib/unicon-runner", True, False),
    ],
)
def test_only_a_user_setup_made_is_taken_again(
    machine: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    uid: int,
    home: str,
    system: bool,
    taken: bool,
) -> None:
    found = SimpleNamespace(pw_uid=uid, pw_shell="/usr/sbin/nologin", pw_dir=home)
    monkeypatch.setattr(machine.pwd, "getpwnam", lambda _: found)
    wanted = Path("/home/unicon-grader") if not system else machine.RUNNER_STATE

    assert machine.taken("unicon-x", wanted, system=system) is taken


def test_the_subordinate_ids_are_counted_over_every_range(
    machine: ModuleType, tmp_path: Path
) -> None:
    table = tmp_path / "subuid"
    table.write_text("other:100000:65536\nunicon-grader:165536:30000\n")
    assert machine.subordinate_count(table, "unicon-grader") == 30000
    table.write_text(table.read_text() + "unicon-grader:300000:40000\n")
    assert machine.subordinate_count(table, "unicon-grader") == 70000


def test_an_update_keeps_only_the_exec_image(
    machine: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    done: list[tuple[str, ...]] = []

    def docker(*arguments: str, **_: object) -> str:
        done.append(arguments)
        if arguments[:2] == ("image", "inspect"):
            return "sha256:new\n"
        if arguments[:2] == ("image", "ls"):
            return "sha256:old\nsha256:new\nsha256:old\nsha256:runner\n"
        return ""

    monkeypatch.setattr(machine, "docker", docker)

    machine.keep_only(EXEC)

    assert done[0] == ("container", "prune", "--force")
    assert done[-1] == ("image", "rm", "--force", "sha256:old", "sha256:runner")


# Setup's order, with everything it runs stubbed.


@pytest.fixture
def stubbed(
    machine: ModuleType,
    with_exec: None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> list[tuple[str, ...]]:
    """setup's way of changing the machine replaced by a record of each
    command and step, in order, and its files moved under `tmp_path`. The
    machine has 64 GiB, 8 CPUs, and 60 GiB free of 100 under Docker's data
    root, 5 of it already the cache's."""
    done: list[tuple[str, ...]] = []

    def run(*command: str, **_: object) -> subprocess.CompletedProcess[str]:
        done.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    def docker(*arguments: str, **_: object) -> str:
        """Two containers running, and, asked about a daemon that has
        stopped, the empty line the CLI prints."""
        done.append(("docker", *arguments))
        if arguments[0] == "ps":
            return "c1 c2\n"
        if arguments[-1] == "{{.DockerRootDir}}":
            return f"{tmp_path}\n"
        if arguments[:2] == ("volume", "inspect"):
            return f"{tmp_path / 'cache'}\n"
        return "\n"

    def as_user(uid: int, *command: str, **_: object) -> str:
        done.append(("as", *command))
        return ""

    def step(name: str, answer: object = None) -> Any:
        def stub(*_: object, **__: object) -> object:
            done.append((name,))
            return answer

        return stub

    def asked(prompt: str) -> str:
        done.append(("getpass",))
        return "the-token\n"

    monkeypatch.setattr(machine, "run", run)
    monkeypatch.setattr(machine, "docker", docker)
    monkeypatch.setattr(
        machine,
        "docker_done",
        lambda *a, **_: subprocess.CompletedProcess(a, 1, "", ""),
    )
    monkeypatch.setattr(machine, "as_user", as_user)
    monkeypatch.setattr(machine.getpass, "getpass", asked)
    grader = SimpleNamespace(pw_uid=1001, pw_gid=1001, pw_dir=str(tmp_path))
    monkeypatch.setattr(machine, "make_users", step("make users", grader))
    for name in (
        "disable_root_docker",
        "allow_rootlesskit",
        "count_kills_locally",
        "start_daemon",
        "pull",
        "keep_only",
        "install_runner",
    ):
        monkeypatch.setattr(machine, name, step(name))
    monkeypatch.setattr(machine, "address_of", lambda _: "203.0.113.12")
    monkeypatch.setattr(machine, "memory_total", lambda: 2**36)
    monkeypatch.setattr(machine, "used", lambda _: 5 * 2**30)
    monkeypatch.setattr(
        machine.shutil,
        "disk_usage",
        lambda _: SimpleNamespace(total=100 * 2**30, free=60 * 2**30),
    )
    monkeypatch.setattr(machine, "architecture", lambda: "aarch64")
    monkeypatch.setattr(machine.os, "geteuid", lambda: 0)
    monkeypatch.setattr(machine.os, "chown", lambda *_, **__: None)
    monkeypatch.setattr(machine.shutil, "which", lambda tool: f"/usr/bin/{tool}")

    def getpwnam(name: str) -> SimpleNamespace:
        """Each user as setup makes it."""
        grader = name == "unicon-grader"
        home = f"/home/{name}" if grader else str(machine.RUNNER_STATE)
        uid = 1001 if grader else 999
        return SimpleNamespace(
            pw_uid=uid, pw_gid=uid, pw_shell="/usr/sbin/nologin", pw_dir=home
        )

    monkeypatch.setattr(machine.pwd, "getpwnam", getpwnam)
    for name in ("UNITS", "WALL_FILE", "TOLD", "SOCKET_TMPFILES", "HOSTS"):
        monkeypatch.setattr(machine, name, tmp_path / name.lower())
    state = tmp_path / "runner_state"
    monkeypatch.setattr(machine, "RUNNER_STATE", state)
    monkeypatch.setattr(machine, "RUNNER_CONFIG", state / "config.yml")
    (tmp_path / "hosts").write_text("127.0.0.1 localhost\n")
    (tmp_path / "online").write_text("0-7\n")
    monkeypatch.setattr(machine, "ONLINE_CPUS", tmp_path / "online")
    # The daemon of an earlier setup, found by its socket.
    (tmp_path / "docker.sock").touch()
    monkeypatch.setattr(machine, "DAEMON_SOCKET", tmp_path / "docker.sock")
    return done


DISABLE_RUNNER = ("systemctl", "disable", "--now", "unicon-runner.service")
KILL = ("docker", "kill", "c1", "c2")
STOP_DAEMON = ("as", "systemctl", "--user", "stop", "unicon-docker.service")
WALL_DOWN = ("systemctl", "stop", "unicon-wall.service")
WALL_UP = ("systemctl", "restart", "unicon-wall.service")
ENABLE_RUNNER = ("systemctl", "enable", "--now", "unicon-runner.service")


def passing(done: list[tuple[str, ...]], answer: int = 0) -> Any:
    def self_test() -> int:
        done.append(("self_test",))
        return answer

    return self_test


def test_setup_enables_the_runner_last_once_the_self_test_passes(
    machine: ModuleType,
    stubbed: list[tuple[str, ...]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(machine, "self_test", passing(stubbed))

    assert machine.setup(told(machine)) == 0

    assert stubbed[0] == ("getpass",)
    assert stubbed[1] == DISABLE_RUNNER
    order = [stubbed.index(each) for each in (KILL, STOP_DAEMON, WALL_DOWN)]
    assert order == sorted(order)
    # The daemon starts after /etc is written, which rootlesskit copies as
    # it starts, and the old images go once the new exec is pulled.
    assert stubbed.index(WALL_DOWN) < stubbed.index(("start_daemon",))
    assert stubbed.index(("pull",)) < stubbed.index(("keep_only",))
    assert stubbed.index(("start_daemon",)) < stubbed.index(WALL_UP)
    assert stubbed[-2:] == [("self_test",), ENABLE_RUNNER]


def test_setup_run_again_looks_forgejo_up_past_its_old_pin(
    machine: ModuleType,
    stubbed: list[tuple[str, ...]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hosts = tmp_path / "hosts"
    hosts.write_text(
        machine.pinned_hosts(hosts.read_text(), {"forge.example.org": "198.51.100.1"})
    )
    seen: list[str] = []

    def address_of(_: str) -> str:
        seen.append(hosts.read_text())
        return "203.0.113.12"

    monkeypatch.setattr(machine, "address_of", address_of)
    monkeypatch.setattr(machine, "self_test", passing(stubbed))

    machine.setup(told(machine))

    assert "198.51.100.1" not in seen[0]
    assert "203.0.113.12 forge.example.org\n" in hosts.read_text()


def test_setup_writes_what_it_measured_and_what_it_was_told(
    machine: ModuleType,
    stubbed: list[tuple[str, ...]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(machine, "self_test", passing(stubbed))

    machine.setup(told(machine))

    pinned = told(machine, address="203.0.113.12")
    config = tmp_path / "runner_state" / "config.yml"
    assert config.read_text() == machine.runner_config(
        pinned, "the-token", machine.Spec(64512, 8, 30), 25 * 2**30
    )
    assert config.stat().st_mode & 0o777 == 0o600
    assert json.loads((tmp_path / "told").read_text()) == {
        "server": SERVER,
        "uuid": UUID,
        "owner": "org-7",
        "address": "203.0.113.12",
    }
    assert "203.0.113.12 forge.example.org\n" in (tmp_path / "hosts").read_text()
    assert (tmp_path / "wall_file").read_text() == machine.wall_table(
        1001, [machine.Target("203.0.113.12", 443)]
    )
    assert ("docker", "volume", "create", "unicon-cache") in stubbed
    assert (
        tmp_path / "units" / "user-1001.slice.d" / "unicon-memory.conf"
    ).read_text() == (machine.slice_drop_in(65536))


def test_setup_run_again_keeps_the_token(
    machine: ModuleType,
    stubbed: list[tuple[str, ...]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(machine, "self_test", lambda: 0)
    machine.setup(told(machine))
    stubbed.clear()

    machine.setup(told(machine, owner="ours"))

    assert ("getpass",) not in stubbed
    written = json.loads((tmp_path / "runner_state" / "config.yml").read_text())
    connection = written["server"]["connections"]["forgejo"]
    assert connection["token"] == "the-token"
    assert f"ours:docker://{EXEC}" in connection["labels"]


def test_setup_leaves_the_runner_disabled_when_the_self_test_fails(
    machine: ModuleType,
    stubbed: list[tuple[str, ...]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(machine, "self_test", passing(stubbed, 1))

    assert machine.setup(told(machine)) == 1

    assert DISABLE_RUNNER in stubbed
    assert ENABLE_RUNNER not in stubbed


def test_setup_keeps_the_wall_up_when_the_daemon_will_not_stop(
    machine: ModuleType,
    stubbed: list[tuple[str, ...]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(machine, "docker", lambda *a, **_: "29.0.1\n")

    with pytest.raises(machine.MachineError, match="the wall stays up"):
        machine.setup(told(machine))

    assert WALL_DOWN not in stubbed
    assert ENABLE_RUNNER not in stubbed


@pytest.mark.parametrize(
    "changed",
    [{"uuid": "runner-1"}, {"server": "forge.example.org"}, {"owner": "org 7"}],
)
def test_setup_given_something_wrong_changes_nothing(
    machine: ModuleType, stubbed: list[tuple[str, ...]], changed: dict[str, str]
) -> None:
    with pytest.raises(machine.MachineError):
        machine.setup(told(machine, **changed))

    assert stubbed == []


def test_setup_changes_nothing_on_a_machine_the_runner_is_not_pinned_for(
    machine: ModuleType,
    stubbed: list[tuple[str, ...]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(machine, "architecture", lambda: "riscv64")

    with pytest.raises(machine.MachineError, match="no runner is pinned"):
        machine.setup(told(machine))

    assert stubbed == []


def test_the_command_takes_no_token(machine: ModuleType) -> None:
    """The token is asked for, so it is in neither the shell's history nor
    `ps`."""
    given = ["--server", SERVER, "--uuid", UUID, "--owner", "ours"]
    with pytest.raises(SystemExit):
        machine.main(["setup", *given, "--token", "x"])
