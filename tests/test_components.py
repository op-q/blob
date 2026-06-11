import unittest

from assistant_backend.builtin_connectors import default_connectors
from assistant_backend.components import ComponentKind, connector_component


class ComponentTests(unittest.TestCase):
    def test_connector_component_is_built_from_connector_actions(self) -> None:
        github = next(connector for connector in default_connectors() if connector.name == "github")

        component = connector_component(github)

        self.assertEqual(component.id, "connector.github")
        self.assertEqual(component.kind, ComponentKind.CONNECTOR)
        self.assertEqual(component.fields["service"], "github")
        self.assertEqual(component.fields["action_count"], "2")
        self.assertEqual(component.actions[0].name, "list_issues")
        self.assertTrue(component.actions[1].requires_approval)


if __name__ == "__main__":
    unittest.main()
