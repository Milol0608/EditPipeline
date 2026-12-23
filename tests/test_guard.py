import json
import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).parents[1] / ".claude" / "hooks" / "guard.py"
ID = "mcp__00000000-0000-0000-0000-000000000000__"


def code(name, server=None):
    call = {"tool_name": name, "tool_input": {}} | ({"mcp_server": {"name": server}} if server else {})
    return subprocess.run([sys.executable, GUARD], input=json.dumps(call), text=True, capture_output=True).returncode


@pytest.mark.parametrize("name,server,expected", [
    ("mcp__claude_ai_Higgsfield__generate_video", None, 2),
    ("mcp__claude_ai_Higgsfield__some_new_tool", None, 2),
    (ID + "some_new_tool", "Higgsfield MCP", 2),
    (ID + "generate_video", None, 2),
    (ID + "media_upload", None, 2),
    (ID + "gpu_rent", None, 2),
    (ID + "publish_website", None, 2),
    (ID + "ads_studio_get_run", None, 0),
    (ID + "read", None, 0),
    (ID + "estimate_video_cost", "Higgsfield MCP", 0),
    ("mcp__claude_ai_Higgsfield__balance", None, 0),
    ("mcp__github__list_issues", "github", 0),
])
def test_guard(name, server, expected):
    assert code(name, server) == expected


def test_broken_input_does_not_pass():
    assert subprocess.run([sys.executable, GUARD], input="{", text=True, capture_output=True).returncode != 0
