from platform_core.extensions import ExtensionRegistry


def test_register_and_apply():
    registry = ExtensionRegistry()
    registry.register("double", lambda data: data["value"] * 2)
    assert registry.apply("double", {"value": 21}) == [42]


def test_unknown_extension_returns_empty_list():
    assert ExtensionRegistry().apply("missing", {}) == []
