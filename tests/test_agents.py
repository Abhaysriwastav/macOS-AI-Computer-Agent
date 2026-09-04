from computer_agent.agents.application import ApplicationAgent
from computer_agent.agents.file import FileAgent
from computer_agent.agents.intent_router import IntentRouter
from computer_agent.agents.master import MasterAgent


def test_agents_create_results() -> None:
    file_agent = FileAgent()
    app_agent = ApplicationAgent()
    router = IntentRouter()
    master = MasterAgent()

    file_result = file_agent.execute("list files in /tmp")
    app_result = app_agent.execute("open Finder")
    route = router.route("Open Downloads")
    master_result = master.handle("Open Downloads")

    assert file_result["status"] == "ok"
    assert app_result["status"] == "ok"
    assert route in {"fast_path", "complex_path"}
    assert master_result["status"] == "ok"


def test_dynamic_application_discovery_resolves_arbitrary_apps() -> None:
    app_agent = ApplicationAgent()
    res1 = app_agent.execute("open Safari")
    assert res1["status"] == "ok"
    assert res1["result"]["action"] == "launch_app"
    assert res1["result"]["app"] == "Safari"

    res2 = app_agent.execute("launch Visual Studio Code")
    assert res2["status"] == "ok"
    assert res2["result"]["action"] == "launch_app"
    assert "Code" in res2["result"]["app"] or res2["result"]["app"] == "Visual Studio Code"

    res3 = app_agent.execute("launch UnregisteredCustomApp")
    assert res3["status"] == "ok"
    assert res3["result"]["action"] == "launch_app"
    assert "Unregisteredcustomapp" in res3["result"]["app"] or "UnregisteredCustomApp" in res3["result"]["app"]


def test_intent_router_generalizes_to_any_app_intent() -> None:
    router = IntentRouter()
    assert router.route("open Safari") == "fast_path"
    assert router.route("launch Blender") == "fast_path"
    assert router.route("start Terminal") == "fast_path"
    assert router.route("launch CustomUnregisteredTool") == "fast_path"
    assert router.route("open my special app") == "fast_path"
    assert router.route("The weather is nice today", fallback_to_dictation=False) == "complex_path"
    assert router.route("The weather is nice today") == "dictation"


def test_master_agent_system_prompt_includes_general_launch_rules() -> None:
    master = MasterAgent()
    assert "open [app]" in master.system_prompt or "open [app name]" in master.system_prompt
    assert "close [app]" in master.system_prompt
    assert "Reminders" in master.system_prompt
    assert "Screenshots" in master.system_prompt


def test_application_agent_close_app_execution() -> None:
    app_agent = ApplicationAgent()
    res1 = app_agent.execute("close Safari")
    assert res1["status"] == "ok"
    assert res1["result"]["action"] == "close_app"
    assert res1["result"]["app"] == "Safari"

    res2 = app_agent.execute("quit Blender")
    assert res2["status"] == "ok"
    assert res2["result"]["action"] == "close_app"
    assert res2["result"]["app"] == "Blender"


def test_intent_router_phase2_intents() -> None:
    router = IntentRouter()
    assert router.route("close Safari") == "fast_path"
    assert router.route("quit Blender") == "fast_path"
    assert router.route("take a screenshot") == "fast_path"
    assert router.route("capture the screen") == "fast_path"
    assert router.route("remind me in 10 minutes to check server") == "fast_path"
    assert router.route("list reminders") == "fast_path"
    assert router.route("open image in preview") == "fast_path"
    assert router.route("inspect image") == "fast_path"
    assert router.route("open settings") == "fast_path"
    assert router.route("open battery settings") == "fast_path"
    assert router.route("navigate to wifi") == "fast_path"
    assert router.route("click Save") == "fast_path"
    assert router.route("click button OK") == "fast_path"
    assert router.route("open File menu") == "fast_path"


def test_master_agent_settings_and_ui_click_handling() -> None:
    master = MasterAgent()

    # Settings navigation
    res_set = master.handle("open battery settings")
    assert res_set["status"] == "ok"
    assert res_set["result"]["action"] == "open_setting_pane"
    assert res_set["result"]["pane"] == "battery"

    # UI Element click
    res_click = master.handle("click Save")
    assert res_click["status"] == "ok"
    assert res_click["result"]["action"] == "click_element_by_text"
    assert res_click["result"]["text"] == "Save"

    # Menu item open
    res_menu = master.handle("open File menu")
    assert res_menu["status"] == "ok"
    assert res_menu["result"]["action"] == "open_menu_item"
    assert res_menu["result"]["menu"] == "File"



