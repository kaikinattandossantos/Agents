from __future__ import annotations

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parent.parent


class DockerSetupTests(unittest.TestCase):
    def test_dockerfile_exists_and_uses_python_3143(self) -> None:
        dockerfile = ROOT / "Dockerfile"

        self.assertTrue(dockerfile.exists())
        content = dockerfile.read_text(encoding="utf-8")
        self.assertIn("FROM python:3.14.3-slim", content)
        self.assertIn("EXPOSE 8000", content)
        self.assertIn("PORT=${PORT:-8000}", content)
        self.assertIn("127.0.0.1:{port}/", content)

    def test_docker_compose_exists_and_defines_statcore_service(self) -> None:
        compose_file = ROOT / "docker-compose.yml"

        self.assertTrue(compose_file.exists())
        content = compose_file.read_text(encoding="utf-8")
        self.assertIn("statcore:", content)
        self.assertIn("build:", content)
        self.assertIn("env_file:", content)
        self.assertIn(".env", content)
        self.assertIn("8000:8000", content)

    def test_entrypoint_exists_and_supports_optional_migrations(self) -> None:
        entrypoint = ROOT / "docker" / "entrypoint.sh"

        self.assertTrue(entrypoint.exists())
        content = entrypoint.read_text(encoding="utf-8")
        self.assertIn("RUN_MIGRATIONS", content)
        self.assertIn("alembic upgrade head", content)
        self.assertIn("if [ \"$#\" -eq 0 ]", content)
        self.assertIn("uvicorn main:app", content)
        self.assertIn("exec \"$@\"", content)

    def test_dockerignore_exists_and_ignores_local_noise(self) -> None:
        dockerignore = ROOT / ".dockerignore"

        self.assertTrue(dockerignore.exists())
        content = dockerignore.read_text(encoding="utf-8")
        self.assertIn(".venv", content)
        self.assertIn("__pycache__", content)
        self.assertIn(".git", content)


if __name__ == "__main__":
    unittest.main()
