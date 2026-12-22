import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dotenv import load_dotenv

from evolution.project_config import (
    SHARED_CONFIGURATION_VARIABLES,
    load_project_environment,
)


class ProjectEnvironmentLoadingTests(unittest.TestCase):
    def test_loads_shared_settings_without_overriding_process_environment(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text(
                "\n".join(
                    "{}=file-dummy-{}".format(name, index)
                    for index, name in enumerate(
                        sorted(SHARED_CONFIGURATION_VARIABLES)
                    )
                ),
                encoding="utf-8",
            )

            with patch.dict(
                os.environ,
                {"INTERNAL_EVENT_TOKEN": "process-dummy-token"},
                clear=True,
            ):
                load_project_environment(env_path)

                for index, name in enumerate(
                    sorted(SHARED_CONFIGURATION_VARIABLES)
                ):
                    expected = (
                        "process-dummy-token"
                        if name == "INTERNAL_EVENT_TOKEN"
                        else "file-dummy-{}".format(index)
                    )
                    self.assertEqual(os.environ.get(name), expected)

    def test_database_url_remains_loaded_from_database_env(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root_env = Path(temp_dir) / ".env"
            database_env = Path(temp_dir) / "database.env"
            root_env.write_text(
                "DATABASE_URL=root-dummy-database-url\n"
                "INTERNAL_EVENT_TOKEN=root-dummy-token\n",
                encoding="utf-8",
            )
            database_env.write_text(
                "DATABASE_URL=database-dummy-database-url\n",
                encoding="utf-8",
            )

            with patch.dict(os.environ, {}, clear=True):
                load_project_environment(root_env)
                self.assertNotIn("DATABASE_URL", os.environ)

                load_dotenv(dotenv_path=database_env, override=False)
                self.assertEqual(
                    os.environ.get("DATABASE_URL"),
                    "database-dummy-database-url",
                )

            with patch.dict(
                os.environ,
                {"DATABASE_URL": "process-dummy-database-url"},
                clear=True,
            ):
                load_project_environment(root_env)
                load_dotenv(dotenv_path=database_env, override=False)
                self.assertEqual(
                    os.environ.get("DATABASE_URL"),
                    "process-dummy-database-url",
                )


if __name__ == "__main__":
    unittest.main()
