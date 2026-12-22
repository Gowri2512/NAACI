import ast
import unittest
from pathlib import Path


USER_SERVICE_SOURCE = (
    Path(__file__).resolve().parents[1]
    / "backend"
    / "user_service"
    / "main.py"
)


class UserServiceHealthRouteTests(unittest.TestCase):
    def test_user_service_registers_exactly_one_health_route(self):
        tree = ast.parse(USER_SERVICE_SOURCE.read_text(encoding="utf-8"))
        health_routes = []

        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in node.decorator_list:
                if (
                    isinstance(decorator, ast.Call)
                    and isinstance(decorator.func, ast.Attribute)
                    and isinstance(decorator.func.value, ast.Name)
                    and decorator.func.value.id == "app"
                    and decorator.func.attr == "get"
                    and decorator.args
                    and isinstance(decorator.args[0], ast.Constant)
                    and decorator.args[0].value == "/health"
                ):
                    health_routes.append(node.name)

        self.assertEqual(health_routes, ["health_check"])


if __name__ == "__main__":
    unittest.main()
