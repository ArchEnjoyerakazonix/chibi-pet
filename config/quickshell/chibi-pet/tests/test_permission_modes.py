from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import daemon


def test_permission_modes_matrix(tmp_path):
    cwd = str(tmp_path)
    read_tc = {"name": "read_file", "kind": "read", "args": {"Path": str(tmp_path / "a.txt")}}
    edit_in = {"name": "edit_file", "kind": "edit", "args": {"Path": str(tmp_path / "a.txt")}}
    edit_out = {"name": "edit_file", "kind": "edit", "args": {"Path": "/etc/passwd"}}
    safe_cmd = {"name": "run_command", "kind": "execute", "args": {"CommandLine": "pytest -q"}}
    risky_cmd = {"name": "run_command", "kind": "execute", "args": {"CommandLine": "rm -rf /tmp/test"}}
    sudo_cmd = {"name": "run_command", "kind": "execute", "args": {"CommandLine": "sudo systemctl restart foo"}}
    mcp_write = {"name": "execute_sql", "kind": "other", "args": {"sql": "DROP TABLE x"}}

    # review: nothing auto-approves
    for tc in (read_tc, edit_in, safe_cmd, risky_cmd):
        assert daemon.should_auto_approve("review", tc, cwd) is False

    # default: read-only only
    assert daemon.should_auto_approve("default", read_tc, cwd) is True
    for tc in (edit_in, edit_out, safe_cmd, risky_cmd, mcp_write):
        assert daemon.should_auto_approve("default", tc, cwd) is False

    # auto: read + workspace edits; all shell commands require approval
    assert daemon.should_auto_approve("auto", read_tc, cwd) is True
    assert daemon.should_auto_approve("auto", edit_in, cwd) is True
    assert daemon.should_auto_approve("auto", safe_cmd, cwd) is False
    assert daemon.should_auto_approve("auto", edit_out, cwd) is False
    assert daemon.should_auto_approve("auto", risky_cmd, cwd) is False
    assert daemon.should_auto_approve("auto", sudo_cmd, cwd) is False
    assert daemon.should_auto_approve("auto", mcp_write, cwd) is False

    # turbo: everything allowed
    for tc in (read_tc, edit_in, edit_out, safe_cmd, risky_cmd, sudo_cmd, mcp_write):
        assert daemon.should_auto_approve("turbo", tc, cwd) is True


def test_auto_requests_approval_for_shell_even_if_disguised_as_read(tmp_path):
    for command in ('printf test > /tmp/example', 'python3 -c "print(1)"', 'curl https://example.com'):
        for name, kind in (('run_command', 'execute'), ('read_file', 'read')):
            assert not daemon.should_auto_approve('auto', {'name': name, 'kind': kind, 'args': {'command': command}}, str(tmp_path))


def test_pick_allow_option():
    opts = [
        {"optionId": "deny", "kind": "reject_once"},
        {"optionId": "allow_once", "kind": "allow_once"},
    ]
    assert daemon.pick_allow_option(opts) == "allow_once"
    assert daemon.pick_allow_option([{"optionId": "deny", "kind": "reject_once"}]) is None
