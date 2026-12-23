"""Stops Higgsfield calls that could spend credits or upload files without approval.

Runs before MCP calls. Read-only tools pass. A paid or upload call passes only if it matches,
exactly, a request the user approved with `vp paid approve`, and each approval works once.

When the server is named Higgsfield, every tool not listed as read-only needs approval. A
connector can also appear under a random id with no name; then only the tools matched by SPENDS
do, so a tool Higgsfield adds later is not caught until it is listed here.
"""

import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

READ_ONLY = {
    "balance", "estimate_audio_cost", "estimate_image_cost", "estimate_video_cost", "editing_room_get_prices",
    "get_presets", "get_preset_instructions", "job_display", "jobs_wait", "list_voices", "models_explore",
    "show_generation_by_ids", "show_generations", "show_medias", "show_plans_and_credits", "transactions",
    "media_confirm",  # completes an upload that was itself approved
}
SPENDS = re.compile(
    r"^(animation_actions|apps_invoke|cancel_trial_auto_renewal|renew_trial_auto_renewal|canvas_(add|create|run|update)"
    r"|editing_room_(create_project|render_timeline)|elements_create|meta_ads_(connect|write)|participate_in_contest"
    r"|publish_(playable_game|project|website)|request_group_limit_increase|sandbox_exec|season_pass|share_project"
    r"|tiktok_(connect|prepare_publish|reconnect)|update_project_(publication|sharing)|website_(db|secrets|sharing)"
    r"|ads_studio_(?!get|list|quote).*|ai_influencer_(generate|prepare)|build_ai_influencer|create_voice.*"
    r"|create_website|deploy_website|execute_preset|generate_.*|gpu_(generate|job_start|rent|rental_.*)"
    r"|media_(import_url|upload.*)|moodboard_train|motion_control|outpaint_image|reframe|remove_background"
    r"|scene_builder_3d_(create_project|generate_.*|import_asset|run_python)|separate_stems|soul_train_wizard|upscale_.*"
    r"|video_analysis_create|virality_predictor|voice_change)$")


def digest(tool, arguments):
    """Must match vp.paid.digest exactly."""
    kept = {k: v for k, v in arguments.items() if k != "context"}
    return hashlib.sha256(json.dumps([tool, kept], sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def needs_approval(call):
    name = call["tool_name"]
    tool = name.rsplit("__", 1)[-1]
    named = "higgsfield" in (name + json.dumps(call.get("mcp_server") or {})).lower()
    return tool not in READ_ONLY and bool(named or SPENDS.match(tool))


def use_approval(tool, arguments):
    """Find one unused approval for exactly this call and mark it sent."""
    custom = os.environ.get("EDITPIPELINE_HOME")
    home = Path(custom) if custom else Path.home() / "Videos" / "EditPipeline"
    wanted = digest(tool, arguments)
    for ledger in sorted(home.glob("*/ledger.jsonl")):
        state = {}
        for line in ledger.read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            if entry["event"] == "prepared":
                state[entry["request"]] = [entry["digest"], "prepared"]
            elif entry["request"] in state:
                state[entry["request"]][1] = entry["event"]
        for request, (mark, status) in state.items():
            if mark == wanted and status == "approved":
                try:  # creating this file can only succeed once, even if two calls arrive together
                    (ledger.parent / f"sent-{request}").touch(exist_ok=False)
                except FileExistsError:
                    continue
                now = datetime.now(timezone.utc).isoformat(timespec="seconds")
                with ledger.open("a", encoding="utf-8", newline="\n") as file:
                    file.write(json.dumps({"at": now, "event": "sent", "request": request}) + "\n")
                return True
    return False


def main():
    call = json.load(sys.stdin)
    if needs_approval(call) and not use_approval(call["tool_name"].rsplit("__", 1)[-1], call.get("tool_input") or {}):
        print("Blocked by EditPipeline: no unused approval matches this exact Higgsfield call. Prepare it with "
              "`vp paid prepare`, show the user the price, and approve it only after they say yes. "
              "Don't look for another way.", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
