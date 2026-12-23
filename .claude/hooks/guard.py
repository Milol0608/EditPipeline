"""Stops Higgsfield calls that could spend credits or upload files.

Runs before MCP calls. When the server is named Higgsfield, only the read-only
tools below pass. A connector can also appear under a random id with no name;
then only the tools matched by SPENDS are denied, so a tool Higgsfield adds
later is not caught until it is listed here. Approved spending arrives in
milestone 4 (docs/plan.md); until then nothing paid is allowed.
"""

import json
import re
import sys

READ_ONLY = {
    "balance", "estimate_audio_cost", "estimate_image_cost", "estimate_video_cost", "editing_room_get_prices",
    "get_presets", "get_preset_instructions", "job_display", "jobs_wait", "list_voices", "models_explore",
    "show_generation_by_ids", "show_generations", "show_medias", "show_plans_and_credits", "transactions",
}
SPENDS = re.compile(
    r"^(animation_actions|apps_invoke|cancel_trial_auto_renewal|renew_trial_auto_renewal|canvas_(add|create|run|update)"
    r"|editing_room_(create_project|render_timeline)|elements_create|meta_ads_(connect|write)|participate_in_contest"
    r"|publish_(playable_game|project|website)|request_group_limit_increase|sandbox_exec|season_pass|share_project"
    r"|tiktok_(connect|prepare_publish|reconnect)|update_project_(publication|sharing)|website_(db|secrets|sharing)"
    r"|ads_studio_(?!get|list|quote).*|ai_influencer_(generate|prepare)|build_ai_influencer|create_voice.*"
    r"|create_website|deploy_website|execute_preset|generate_.*|gpu_(generate|job_start|rent|rental_.*)"
    r"|media_(confirm|import_url|upload.*)|moodboard_train|motion_control|outpaint_image|reframe|remove_background"
    r"|scene_builder_3d_(create_project|generate_.*|import_asset|run_python)|separate_stems|soul_train_wizard|upscale_.*|video_analysis_create"
    r"|virality_predictor|voice_change)$")


def allowed(call: dict) -> bool:
    name = call["tool_name"]
    tool = name.rsplit("__", 1)[-1]
    server = call.get("mcp_server") or {}
    is_higgsfield = "higgsfield" in (name + json.dumps(server)).lower()
    return tool in READ_ONLY or not (is_higgsfield or SPENDS.match(tool))


if __name__ == "__main__":
    if not allowed(json.load(sys.stdin)):
        print("Blocked by EditPipeline: this Higgsfield tool can spend credits, upload files or change the account. "
              "Paid steps aren't supported yet. Tell the user; don't look for another way.", file=sys.stderr)
        sys.exit(2)
