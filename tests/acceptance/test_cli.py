"""
test_cli.py -- Tests for reqtool CLI commands.

Covers: init (blank, defaults, demo), validate, verify, export, import,
new, show, history, diff, stats, openapi, version.
"""
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from reqtool.cli import cli


def run(*args, cwd=None):
    runner = CliRunner(mix_stderr=False)
    return runner.invoke(cli, list(args), catch_exceptions=False)


# ===========================================================================
# req init
# ===========================================================================

class TestInitBlank:
    def test_init_creates_config(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result = runner.invoke(cli, ["init", "--id", "test", "--title", "Test"])
        assert result.exit_code == 0, result.output
        assert (tmp_path / ".reqtool" / "config.yaml").exists()

    def test_init_creates_dirs(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        runner.invoke(cli, ["init", "--id", "test", "--title", "Test"])
        for d in ("requirements", "principles", "decisions", ".reqtool"):
            assert (tmp_path / d).is_dir()

    def test_init_creates_enums(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        runner.invoke(cli, ["init", "--id", "test", "--title", "Test"])
        assert (tmp_path / ".reqtool" / "enums.yaml").exists()

    def test_init_twice_fails(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        runner.invoke(cli, ["init", "--id", "test", "--title", "Test"])
        result = runner.invoke(cli, ["init", "--id", "test", "--title", "Test"])
        assert result.exit_code != 0


class TestInitFinish:
    """#388: every variant makes a product to work in, a first commit, and next steps that match."""

    def _git(self, root, *args):
        import subprocess
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)

    def test_agile_makes_a_product_a_commit_and_opens_on_work(self, tmp_path):
        import yaml
        result = CliRunner().invoke(cli, ["init", "agile", "--id", "shop", "--title", "Shop App",
                                          "--principles", "none", "--repo", str(tmp_path)])
        assert result.exit_code == 0, result.output
        assert (tmp_path / "products" / "shop" / "_product.yaml").exists()
        cfg = yaml.safe_load((tmp_path / ".reqtool" / "config.yaml").read_text())
        assert cfg["ui"]["default_product"] == "shop" and cfg["ui"]["default_area"] == "work"
        assert self._git(tmp_path, "rev-parse", "--verify", "HEAD").returncode == 0
        assert self._git(tmp_path, "status", "--porcelain").stdout.strip() == ""
        assert "git init" not in result.output and "first commit made" in result.output

    def test_blank_init_makes_a_product_too(self, tmp_path):
        result = CliRunner().invoke(cli, ["init", "--id", "t", "--title", "T", "--repo", str(tmp_path)])
        assert result.exit_code == 0, result.output
        assert (tmp_path / "products" / "t" / "_product.yaml").exists()


class TestInitDefaults:
    def test_init_defaults_creates_principles(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result = runner.invoke(cli, ["init", "defaults", "--id", "x", "--title", "X"])
        assert result.exit_code == 0, result.output
        principles = list((tmp_path / "principles").glob("*.yaml"))
        assert len(principles) >= 15

    def test_init_defaults_creates_workflow(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        runner.invoke(cli, ["init", "defaults", "--id", "x", "--title", "X"])
        from reqtool.fileio import load_yaml
        cfg = load_yaml(tmp_path / ".reqtool" / "config.yaml")
        assert "workflow" in cfg

    def test_init_defaults_creates_templates(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        runner.invoke(cli, ["init", "defaults", "--id", "x", "--title", "X"])
        assert (tmp_path / ".reqtool" / "templates.yaml").exists()

    def test_init_defaults_populates_enums(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        runner.invoke(cli, ["init", "defaults", "--id", "x", "--title", "X"])
        from reqtool.fileio import load_yaml
        enums = load_yaml(tmp_path / ".reqtool" / "enums.yaml")
        assert len(enums.get("team", [])) > 0
        assert len(enums.get("nfr_keys", [])) > 0

    def test_init_defaults_principle_domains(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        runner.invoke(cli, ["init", "defaults", "--id", "x", "--title", "X"])
        from reqtool.store import Store
        s = Store(tmp_path)
        s.load()
        areas = {p.get("area") for p in s.principle_map().values()}
        # Every default area has a pack, and `init defaults` includes them all
        assert len(areas) == 10

    def test_init_defaults_output_mentions_count(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result = runner.invoke(cli, ["init", "defaults", "--id", "x", "--title", "X"])
        assert "principles" in result.output


@pytest.fixture(scope="class")
def demo_repo(tmp_path_factory):
    """One generated demo shared by the tests in the class (building the product family takes a few seconds)."""
    root = tmp_path_factory.mktemp("demo")
    result = CliRunner().invoke(cli, ["init", "demo", "--repo", str(root)])
    assert result.exit_code == 0, result.output
    return root, result.output


class TestInitDemo:
    def test_init_demo_creates_requirements_and_work_items(self, demo_repo):
        root, _ = demo_repo
        assert len(list((root / "requirements").glob("*.yaml"))) >= 240          # needs and system requirements
        assert len(list((root / "work").glob("*.yaml"))) >= 150                  # themes to tasks and issues (#380)
        assert len(list((root / "requirements" / "modules").glob("*/_module.yaml"))) == 3

    def test_init_demo_creates_product(self, demo_repo):
        root, _ = demo_repo
        assert (root / "products" / "env-sensor-v1" / "_product.yaml").exists()

    def test_init_demo_creates_the_product_family(self, demo_repo):
        root, _ = demo_repo
        products = {p.parent.name for p in (root / "products").glob("*/_product.yaml")}
        assert {"env-sensor-v1", "thread_gateway", "cloud_platform", "companion_app",
                "sensor_pro", "sensor_lite", "sensor_industrial"} <= products

    def test_init_demo_creates_pending_decisions_and_no_tbds(self, demo_repo):
        root, _ = demo_repo
        texts = [p.read_text() for p in (root / "decisions").glob("*.yaml")]
        assert len([t for t in texts if "status: proposed" in t]) >= 10
        assert not any("type: tbd" in t or "TBD-" in t for t in texts)

    def test_init_demo_creates_principles(self, demo_repo):
        root, _ = demo_repo
        assert len(list((root / "principles").glob("*.yaml"))) >= 100

    def test_init_demo_output_summary(self, demo_repo):
        _, output = demo_repo
        assert "requirements" in output
        assert "principles" in output
        assert "stories" in output and "issues" in output


# ===========================================================================
# req new
# ===========================================================================

class TestNew:
    def _init(self, runner):
        return runner.invoke(cli, ["init", "--id", "t", "--title", "T"])

    def test_new_requirement_help(self):
        runner = CliRunner()
        result = runner.invoke(cli, ["new", "requirement", "--help"])
        assert result.exit_code == 0

    def test_new_principle_help(self):
        runner = CliRunner()
        result = runner.invoke(cli, ["new", "principle", "--help"])
        assert result.exit_code == 0

    def test_new_tbd_help(self):
        runner = CliRunner()
        result = runner.invoke(cli, ["new", "tbd", "--help"])
        assert result.exit_code == 0


# ===========================================================================
# req validate
# ===========================================================================

class TestValidateCli:
    def test_validate_clean_exit_zero(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        runner.invoke(cli, ["init", "--id", "t", "--title", "T"])
        result = runner.invoke(cli, ["validate"])
        # Clean repo, no errors -- exit 0
        assert result.exit_code == 0

    def test_validate_output_format(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        runner.invoke(cli, ["init", "--id", "t", "--title", "T"])
        result = runner.invoke(cli, ["validate"])
        # Should mention errors and warnings count
        assert result.exit_code == 0  # clean repo, no errors


# ===========================================================================
# req stats
# ===========================================================================

class TestStats:
    """#397: worked out from the repository, with no server, and always for --repo."""

    def _repo(self, root, title, n):
        from reqtool.store import Store
        CliRunner().invoke(cli, ["init", "--id", "t", "--title", title, "--repo", str(root)])
        s = Store(root); s.load()
        for i in range(n):
            s.create_requirement({"title": f"R{i}", "content": {"description": "D"}})

    def test_stats_needs_no_server(self, tmp_path, monkeypatch):
        monkeypatch.setenv("REQTOOL_API", "http://127.0.0.1:9")  # nothing listens there
        self._repo(tmp_path, "T", 3)
        result = CliRunner().invoke(cli, ["stats", "--repo", str(tmp_path)])
        assert result.exit_code == 0, result.output
        assert "Total:        3" in result.output

    def test_stats_reads_the_repo_it_is_given(self, tmp_path, monkeypatch):
        monkeypatch.setenv("REQTOOL_API", "http://127.0.0.1:9")
        a, b = tmp_path / "a", tmp_path / "b"
        a.mkdir(); b.mkdir()
        self._repo(a, "A", 1)
        self._repo(b, "B", 4)
        monkeypatch.chdir(a)
        result = CliRunner().invoke(cli, ["stats", "--repo", str(b)])
        assert result.exit_code == 0, result.output
        assert "Total:        4" in result.output


# ===========================================================================
# req diff
# ===========================================================================

class TestDiffCli:
    def _git(self, root, *args):
        import subprocess
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)

    def test_diff_needs_no_server_and_uses_repo(self, tmp_path, monkeypatch):
        from reqtool.store import Store
        monkeypatch.setenv("REQTOOL_API", "http://127.0.0.1:9")
        root = tmp_path / "r"
        root.mkdir()
        CliRunner().invoke(cli, ["init", "--id", "t", "--title", "T", "--repo", str(root)])
        self._git(root, "config", "user.email", "t@t")
        self._git(root, "config", "user.name", "t")
        self._git(root, "add", "-A")
        self._git(root, "commit", "-q", "-m", "base", "--allow-empty")
        s = Store(root); s.load()
        s.create_requirement({"id": "REQ-001", "title": "Added one", "content": {"description": "D"}})
        self._git(root, "add", "-A")
        self._git(root, "commit", "-q", "-m", "add")
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(cli, ["diff", "--since", "HEAD~1", "--repo", str(root)])
        assert result.exit_code == 0, result.output
        assert "+ REQ-001" in result.output and "Added one" in result.output

    def test_diff_outside_git_is_a_clear_error(self, tmp_path):
        result = CliRunner().invoke(cli, ["diff", "--repo", str(tmp_path)])
        assert result.exit_code != 0


# ===========================================================================
# req openapi
# ===========================================================================

class TestOpenApi:
    def test_openapi_to_stdout(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        runner.invoke(cli, ["init", "--id", "t", "--title", "T"])
        result = runner.invoke(cli, ["openapi"])
        assert result.exit_code == 0
        assert "openapi" in result.output.lower() or "paths" in result.output.lower()

    def test_openapi_to_file(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        runner.invoke(cli, ["init", "--id", "t", "--title", "T"])
        out_path = str(tmp_path / "spec.yaml")
        result = runner.invoke(cli, ["openapi", "-o", out_path])
        assert result.exit_code == 0
        assert (tmp_path / "spec.yaml").exists()


# ===========================================================================
# req version
# ===========================================================================

class TestVersion:
    def test_version_in_package(self):
        """Version is exposed as __version__, not as a CLI command."""
        from reqtool import __version__
        assert isinstance(__version__, str) and len(__version__) > 0

    def test_no_version_command(self):
        assert "version" not in cli.commands


# ===========================================================================
# req show / history
# ===========================================================================

class TestShowHistory:
    def test_show_requirement(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        runner.invoke(cli, ["init", "--id", "t", "--title", "T"])
        from reqtool.store import Store
        s = Store(tmp_path); s.load()
        s.create_requirement({"id": "REQ-001", "title": "T",
            "content": {"description": "D", "rationale": "", "extended_description": ""}})
        result = runner.invoke(cli, ["show", "REQ-001"])
        assert result.exit_code == 0
        assert "REQ-001" in result.output

    def test_history_requirement(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        runner.invoke(cli, ["init", "--id", "t", "--title", "T"])
        from reqtool.store import Store
        s = Store(tmp_path); s.load()
        s.create_requirement({"id": "REQ-001", "title": "T",
            "content": {"description": "D", "rationale": "", "extended_description": ""}})
        result = runner.invoke(cli, ["history", "REQ-001"])
        assert result.exit_code == 0


# ===========================================================================
# req export
# ===========================================================================

class TestExportCli:
    def _init(self, runner, td):
        runner.invoke(cli, ["init", "--id", "t", "--title", "T"])
        from reqtool.store import Store
        s = Store(td); s.load()
        s.create_requirement({"id": "REQ-001", "title": "T",
            "content": {"description": "D", "rationale": "", "extended_description": ""}})

    def test_export_csv(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        self._init(runner, tmp_path)
        result = runner.invoke(cli, ["export", "csv"])
        assert result.exit_code == 0
        exports = list((tmp_path / "exports").glob("*.csv"))
        assert len(exports) >= 1

    def test_export_markdown(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        self._init(runner, tmp_path)
        result = runner.invoke(cli, ["export", "markdown"])
        assert result.exit_code == 0

    def test_export_jsx(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        self._init(runner, tmp_path)
        result = runner.invoke(cli, ["export", "jsx"])
        assert result.exit_code == 0


# ===========================================================================
# Command registration sanity
# ===========================================================================

class TestCommandRegistration:
    def test_all_commands_registered(self):
        expected = {"init", "validate", "verify", "export", "import",
                    "new", "show", "history", "serve", "diff", "stats", "openapi"}
        registered = set(cli.commands.keys())
        missing = expected - registered
        assert not missing, f"Missing CLI commands: {missing}"

    def test_init_subcommands(self):
        init_cmd = cli.commands.get("init")
        assert init_cmd is not None
        assert hasattr(init_cmd, "commands")
        assert "defaults" in init_cmd.commands
        assert "demo" in init_cmd.commands

    def test_export_subcommands(self):
        export_cmd = cli.commands.get("export")
        assert export_cmd is not None


class TestServeFlags:
    def test_serve_flags_accepted(self, tmp_path):
        import unittest.mock as mock
        runner = CliRunner()
        with mock.patch("uvicorn.run"), mock.patch("reqtool.commands.server._launch_ui_auto") as mock_launch:
            res_browser = runner.invoke(cli, ["serve", "--repo", str(tmp_path), "--browser"])
            assert res_browser.exit_code == 0
            mock_launch.assert_called_with("127.0.0.1", 8765, is_app=False)

            res_app = runner.invoke(cli, ["serve", "--repo", str(tmp_path), "--app"])
            assert res_app.exit_code == 0
            mock_launch.assert_called_with("127.0.0.1", 8765, is_app=True)

