"""#398: scriptable ``req new``, ``req baseline``, readable ``req show``, and a README that matches the CLI."""
import json
import re
import shlex
import subprocess
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from groma.cli import cli
from groma.store import Store

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setenv("GROMA_API", "http://127.0.0.1:9")  # nothing listens there: the CLI must not need a server
    root = tmp_path / "r"
    root.mkdir()
    for args in (["init", "-q"], ["config", "user.email", "ada@example.com"], ["config", "user.name", "Ada"]):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
    ok("init", "agile", "--id", "t", "--title", "T", "--principles", "none", "--repo", str(root))
    return root


def invoke(*args, **kw):
    return CliRunner().invoke(cli, list(args), **kw)


def ok(*args, **kw):
    result = invoke(*args, **kw)
    assert result.exit_code == 0, result.output
    return result.output


def new(repo, *args, **kw):
    return ok("new", *args, "--repo", str(repo), **kw)


def items(repo):
    store = Store(repo)
    store.load()
    return {r["id"]: r for r in store.requirement_map().values()}


def commit(repo, message="work"):
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=repo, check=True, capture_output=True)


class TestNewWithoutPrompts:
    def test_story_under_a_parent_given_by_id(self, repo):
        new(repo, "epic", "--title", "Checkout")
        out = new(repo, "story", "--title", "Pay by card", "--parent", "EP-001")   # any prompt would abort
        found = items(repo)
        assert "US-001" in out
        assert found["US-001"]["req_type"] == "story"
        assert found["US-001"]["parentId"] == found["EP-001"]["uid"]

    def test_all_the_options_are_stored(self, repo):
        new(repo, "task", "--title", "X", "--id", "TK-050", "--description", "Do it", "--rationale", "Because",
            "--owner", "ann", "--assignee", "bob", "--iteration", "S1", "--estimate", "2.5", "--priority", "high",
            "--tag", "a", "--tag", "b", "--domain", "web")
        t = items(repo)["TK-050"]
        assert t["content"]["description"] == "Do it" and t["content"]["rationale"] == "Because"
        assert (t["owner"], t["assignee"], t["iteration"], t["estimate"]) == ("ann", "bob", "S1", 2.5)
        assert (t["priority"], t["tags"], t["domain"]) == ("high", ["a", "b"], "web")

    def test_the_history_names_the_git_user(self, repo):
        new(repo, "story", "--title", "X")
        assert items(repo)["US-001"]["history"][0]["modified_by"] == "Ada"

    def test_product_places_a_top_level_item(self, repo):
        new(repo, "theme", "--title", "X", "--product", "t")
        product = yaml.safe_load((repo / "products" / "t" / "_product.yaml").read_text(encoding="utf-8"))
        assert items(repo)["TH-001"]["uid"] in json.dumps(product["root_requirements"])

    def test_requirement_takes_a_type(self, repo):
        new(repo, "requirement", "--type", "epic", "--title", "X")
        assert items(repo)["EP-001"]["req_type"] == "epic"

    def test_decision_gets_the_next_number(self, repo):
        assert "DEC-001" in new(repo, "decision", "--title", "Which database?", "--description", "Matters for cost")
        assert "DEC-002" in new(repo, "decision", "--title", "Which cloud?")

    def test_principle(self, repo):
        out = new(repo, "principle", "--id", "P-LOG", "--title", "Log it", "--description", "Everything is logged")
        assert "P-LOG" in out

    @pytest.mark.parametrize("args, message", [
        (["story", "--title", "X", "--parent", "EP-999"], "EP-999"),
        (["story", "--title", "X", "--product", "nope"], "nope"),
        (["widget", "--title", "X"], "story"),                   # unknown type: names the ones there are
        (["story", "--title", "X", "--id", "../x"], "id"),
        (["story", "--title", "   "], "title"),
    ])
    def test_bad_input_is_a_clear_error_and_writes_nothing(self, repo, args, message):
        result = invoke("new", *args, "--repo", str(repo))
        assert result.exit_code != 0 and message in result.output and "Traceback" not in result.output
        assert items(repo) == {}

    def test_duplicate_decision_and_principle_ids_are_refused(self, repo):
        for kind, rid in (("decision", "DEC-001"), ("principle", "P-X")):
            new(repo, kind, "--id", rid, "--title", "A")
            result = invoke("new", kind, "--id", rid, "--title", "B", "--repo", str(repo))
            assert result.exit_code != 0 and "already used" in result.output


class TestNewWithPrompts:
    def test_without_a_title_it_asks(self, repo):
        new(repo, "story", input="\nAsked for\n\n\n\n\n")
        assert items(repo)["US-001"]["title"] == "Asked for"

    def test_it_does_not_ask_for_what_was_given(self, repo):
        out = new(repo, "story", "--owner", "ann", input="\nT\n\n\n\n")
        assert "Owner" not in out and items(repo)["US-001"]["owner"] == "ann"

    def test_new_agile_still_works_but_is_hidden(self, repo):
        ok("new-agile", "story", "--title", "Old name", "--repo", str(repo))
        assert "US-001" in items(repo) and "new-agile" not in ok("--help")


class TestValidateNeedsNoServer:
    def test_another_program_on_the_port_is_ignored(self, repo, monkeypatch):
        """`req validate` checks --repo, whatever answers on the server's port."""
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        server = HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)   # answers every request with 501
        threading.Thread(target=server.serve_forever, daemon=True).start()
        monkeypatch.setenv("GROMA_API", f"http://127.0.0.1:{server.server_port}")
        try:
            new(repo, "story", "--title", "Pay", "--description", "D")
            assert "Validation passed" in ok("validate", "--repo", str(repo))
        finally:
            server.shutdown()


def test_validate_strict_fails_on_warnings(repo):
    new(repo, "story", "--title", "Pay", "--description", "D")   # warning: no owner
    assert invoke("validate", "--repo", str(repo)).exit_code == 0
    result = invoke("validate", "--strict", "--repo", str(repo))
    assert result.exit_code == 1 and "--strict" in result.output


class TestShow:
    def test_readable_by_default(self, repo):
        new(repo, "epic", "--title", "Checkout")
        new(repo, "story", "--title", "Pay", "--parent", "EP-001", "--description", "As a buyer I pay")
        out = ok("show", "US-001", "--repo", str(repo))
        for text in ("US-001", "Pay", "story", "backlog", "As a buyer I pay", "EP-001"):
            assert text in out
        assert "content_hash" not in out and "{" not in out
        assert "US-001" in ok("show", "EP-001", "--repo", str(repo))   # children are listed

    def test_json_and_yaml(self, repo):
        new(repo, "story", "--title", "Pay")
        assert json.loads(ok("show", "US-001", "--json", "--repo", str(repo)))["title"] == "Pay"
        assert yaml.safe_load(ok("show", "US-001", "--yaml", "--repo", str(repo)))["title"] == "Pay"

    def test_decisions_and_principles(self, repo):
        new(repo, "decision", "--title", "Which database?", "--description", "Matters")
        new(repo, "principle", "--id", "P-LOG", "--title", "Log it", "--description", "All of it")
        assert "Matters" in ok("show", "DEC-001", "--repo", str(repo))
        assert "All of it" in ok("show", "P-LOG", "--repo", str(repo))

    def test_a_character_the_terminal_lacks_does_not_crash_it(self, repo):
        import os
        import sys
        new(repo, "story", "--title", "Signal \u221265 dBm")
        out = subprocess.run([sys.executable, "-m", "groma.cli", "show", "US-001", "--repo", str(repo)], capture_output=True,
                             env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "cp1252"})
        assert out.returncode == 0 and b"Signal ?65 dBm" in out.stdout, out.stderr

    def test_not_found(self, repo):
        result = invoke("show", "US-404", "--repo", str(repo))
        assert result.exit_code == 1 and "Not found" in result.output


class TestBaseline:
    def test_create_list_and_diff(self, repo):
        new(repo, "story", "--title", "One")
        commit(repo)
        assert "v1" in ok("baseline", "create", "v1", "--repo", str(repo))
        assert "v1" in ok("baseline", "list", "--repo", str(repo))
        new(repo, "story", "--title", "Two")
        commit(repo)
        out = ok("baseline", "diff", "v1", "--repo", str(repo))
        assert "+ US-002" in out and "US-001" not in out
        ok("baseline", "create", "v2", "--repo", str(repo))
        assert "+ US-002" in ok("baseline", "diff", "v1", "v2", "--repo", str(repo))

    def test_uncommitted_changes_block_it_unless_allowed(self, repo):
        new(repo, "story", "--title", "One")
        result = invoke("baseline", "create", "v1", "--repo", str(repo))
        assert result.exit_code != 0 and "US-001" in result.output and "--allow-dirty" in result.output
        assert "US-001" in ok("baseline", "create", "v1", "--allow-dirty", "--repo", str(repo))

    def test_unknown_or_duplicate_name(self, repo):
        assert invoke("baseline", "diff", "nope", "--repo", str(repo)).exit_code != 0
        ok("baseline", "create", "v1", "--repo", str(repo))
        assert invoke("baseline", "create", "v1", "--repo", str(repo)).exit_code != 0

    def test_a_name_git_does_not_allow(self, repo):
        result = invoke("baseline", "create", "x..y", "--repo", str(repo))
        assert result.exit_code == 1 and "cannot be used as a baseline name" in result.output

    def test_outside_git(self, tmp_path):
        result = invoke("baseline", "list", "--repo", str(tmp_path))
        assert result.exit_code != 0 and "git" in result.output


def _documented_commands(name):
    """``(command words, options)`` for each req/groma line in the code blocks of a document."""
    text = (ROOT / name).read_text(encoding="utf-8")
    in_code, previous = False, ""
    for line in map(str.strip, text.splitlines()):
        continued, previous = previous.endswith(("\\", "`")) and not previous.startswith("```"), line
        if line.startswith("```"):
            in_code = not in_code
        elif in_code and not continued and (m := re.match(r"(?:req|groma) (.+)", line)):
            command = re.split(r"\s{2,}|\s#|&&", m.group(1))[0]
            try:
                yield line, shlex.split(re.sub(r"[\[\]]", " ", command))
            except ValueError as exc:
                raise AssertionError(f"{name}: {exc}: {line}")


@pytest.mark.parametrize("doc", ["README.md", "docs/USER_GUIDE.md"])
def test_documented_commands_and_options_exist(doc):
    """Every command line in the docs names a real command, with options and a number of arguments it accepts."""
    import click
    problems, seen = [], 0
    for line, words in _documented_commands(doc):
        seen += 1
        cmd, ctx = cli, click.Context(cli)
        while isinstance(cmd, click.Group) and words and not words[0].startswith("-"):
            sub = cmd.get_command(ctx, words[0])
            if sub is None:
                if cmd is cli or not cmd.invoke_without_command:
                    problems.append(f"no command: {line}")
                break
            cmd, words = sub, words[1:]
        else:
            options = {"--help"} | {o for p in cmd.params if isinstance(p, click.Option) for o in (*p.opts, *p.secondary_opts)}
            problems += [f"no option {w}: {line}" for w in words if w.startswith("--") and w.split("=")[0] not in options]
            takes = {o: p for p in cmd.params if isinstance(p, click.Option) for o in p.opts}
            positional, skip = 0, False
            for w in words:
                if skip:
                    skip = False
                elif w.startswith("-"):
                    skip = w in takes and not takes[w].is_flag
                else:
                    positional += 1
            args = [p for p in cmd.params if isinstance(p, click.Argument)]
            if positional > len(args) and not any(a.nargs == -1 for a in args):
                problems.append(f"too many arguments: {line}")
    assert seen > 10 and not problems, "\n".join(problems)


def test_documented_queries_use_the_real_syntax():
    for name in ("README.md", "docs/USER_GUIDE.md"):
        for expression in re.findall(r"(?:req|groma) query '([^']+)'", (ROOT / name).read_text(encoding="utf-8")):
            assert " = " not in expression and " AND " not in expression, f"{name}: {expression}"
