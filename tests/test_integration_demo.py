from computer_agent.integration.demo_v1 import DemoV1Integration


def test_v1_demo_integration_flow() -> None:
    demo = DemoV1Integration()
    result = demo.run()

    assert result["status"] == "ok"
    assert result["demo_script"][0] == "Open Downloads"
    assert result["verification"]["all_voice_steps_routed"] is True
    assert result["verification"]["global_stop_supported"] is True
    assert result["executor_result"]["status"] == "ok"
