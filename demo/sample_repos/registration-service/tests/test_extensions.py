from registration_service.extensions import ExtensionRegistry


def test_extension_registry_registers_rules():
    registry = ExtensionRegistry()
    registry.register("demo", lambda data: data["x"] + 1)
    assert registry.apply("demo", {"x": 1}) == [2]


def test_clear_removes_rules():
    registry = ExtensionRegistry()
    registry.register("demo", lambda data: data)
    registry.clear("demo")
    assert registry.apply("demo", {}) == []
