"""Tests for BackendFactory api_port / api_secret propagation.

Verifies that factory-built runners inherit api_port and api_secret so
CCDB_API_URL is injected into the subprocess environment.
"""

from __future__ import annotations

from claude_code_core.runner import ClaudeRunner
from tests.backend_helpers import make_backend_factory


class TestFactoryApiPort:
    def test_build_passes_api_port_to_runner(self) -> None:
        factory = make_backend_factory(api_port=8099)
        runner = factory.build(backend="claude")
        assert runner.api_port == 8099

    def test_build_passes_api_secret_to_runner(self) -> None:
        factory = make_backend_factory(api_port=8099, api_secret="s3cret")
        runner = factory.build(backend="claude")
        assert isinstance(runner, ClaudeRunner)
        assert runner.api_secret == "s3cret"

    def test_build_without_api_port_leaves_none(self) -> None:
        factory = make_backend_factory()
        runner = factory.build(backend="claude")
        assert runner.api_port is None

    def test_api_port_in_env(self) -> None:
        factory = make_backend_factory(api_port=8099)
        runner = factory.build(backend="claude")
        env = runner._build_env()
        assert env["CCDB_API_URL"] == "http://127.0.0.1:8099"

    def test_no_api_port_means_no_env_var(self) -> None:
        factory = make_backend_factory()
        runner = factory.build(backend="claude")
        env = runner._build_env()
        assert "CCDB_API_URL" not in env

    def test_api_port_set_after_init(self) -> None:
        """setup_bridge sets factory.api_port after construction."""
        factory = make_backend_factory()
        assert factory.api_port is None
        factory.api_port = 9090
        runner = factory.build(backend="claude")
        assert runner.api_port == 9090

    def test_codex_backend_also_gets_api_port(self) -> None:
        factory = make_backend_factory(api_port=8099)
        runner = factory.build(backend="codex")
        assert runner.api_port == 8099
        env = runner._build_env()
        assert env["CCDB_API_URL"] == "http://127.0.0.1:8099"
