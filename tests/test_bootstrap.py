def test_bootstrap_package_imports() -> None:
    import computer_agent

    assert computer_agent.__version__ == "0.1.0"
