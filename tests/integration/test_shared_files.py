"""#352: reviews, comments, saved filters and preferences are one file per record, so clones merge without conflicts."""
import subprocess

import pytest
from click.testing import CliRunner

from groma.cli import cli
from groma.features import notifications, reviews
from groma.fileio import load_yaml, save_yaml
from groma.store import Store
from groma.stores.records import RecordFolder, file_name


def git(root, *args):
    r = subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.com", *args], cwd=root,
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def opened(root, mode=None) -> Store:
    if mode:
        path = root / ".groma" / "config.yaml"
        save_yaml(path, {**((load_yaml(path) if path.exists() else None) or {}), "mode": mode})
    s = Store(root)
    s.load()
    return s


def an_item(store, title="Pay by card"):
    return store.create_requirement({"title": title, "req_type": "functional", "content": {"description": "The shop shall take cards."}})


@pytest.fixture(autouse=True)
def the_mode_of_the_repository(monkeypatch):
    monkeypatch.delenv("GROMA_MODE", raising=False)   # `req serve` sets it for the process, so another test may have


@pytest.fixture
def clones(tmp_path):
    """Two clones of one repository with one item, and no merge driver, as when GitHub merges a pull request."""
    a = tmp_path / "a"
    assert CliRunner().invoke(cli, ["init", "--repo", str(a), "--id", "r", "--title", "R"]).exit_code == 0
    uid = an_item(opened(a, "shared-repo"))["uid"]
    git(a, "add", "-A")
    git(a, "commit", "-qm", "item")
    git(tmp_path, "clone", "-q", str(a), "b")
    return a, tmp_path / "b", uid


def merge(a, b):
    for root in (a, b):
        git(root, "add", "-A")
        git(root, "commit", "-qm", f"work in {root.name}")
    git(a, "pull", "-q", "--no-rebase", "--no-edit", str(b), "HEAD")


def test_the_same_kinds_of_change_in_two_clones_merge_without_conflicts(clones):
    a, b, uid = clones
    for root, who, other in ((a, "ann", "bob"), (b, "bob", "ann")):
        s = opened(root)
        s.add_comment(uid, f"{who} thinks so", who)
        reviews.request_review(s, uid, [other], who)
        s.save_filter_preset({"id": f"p-{who}", "label": f"For {who}"})
        notifications.set_prefs(s, who, ["mention"], False)
        notifications.deliver(s, "status_changed", {"uid": uid, "from": "draft", "to": "ready"})
    merge(a, b)
    s = opened(a)
    assert {c["author"] for c in s.get_comments(uid)} == {"ann", "bob"}
    assert {r["reviewer"] for r in reviews.list_requests(s)} == {"ann", "bob"}
    assert [p["id"] for p in s.list_filter_presets()] == ["p-ann", "p-bob"]
    assert notifications.get_prefs(s, "bob")["events"] == ["mention"]


def test_two_clones_that_split_the_same_old_files_still_merge(clones):
    a, b, uid = clones
    save_yaml(a / "comments" / f"{uid}.yaml", [{"uid": "c1", "text": "Old", "author": "ann", "created_at": "2026-01-01T00:00:00Z"}])
    save_yaml(a / ".groma" / "filter_presets.yaml", [{"id": "old", "label": "Old"}])
    git(a, "add", "-A")
    git(a, "commit", "-qm", "old layout")
    git(b, "pull", "-q", "--ff-only")
    for root, who in ((a, "ann"), (b, "bob")):
        s = opened(root)
        s.add_comment(uid, "New", who)
        s.save_filter_preset({"id": who, "label": who})
    merge(a, b)
    s = opened(a)
    assert [c["text"] for c in s.get_comments(uid)] == ["Old", "New", "New"]
    assert {p["id"] for p in s.list_filter_presets()} == {"old", "ann", "bob"}
    assert not (a / "comments" / f"{uid}.yaml").exists()


def test_a_mention_and_a_review_request_reach_the_inbox_of_the_other_clone(clones):
    a, b, uid = clones
    s = opened(a)
    s.add_comment(uid, "What do you think, @bob?", "ann")
    s.add_comment(uid, "Note to self, @ann", "ann")
    reviews.request_review(s, uid, ["bob"], "ann")
    git(a, "add", "-A")
    git(a, "commit", "-qm", "ask")
    git(b, "pull", "-q", "--ff-only")
    s = opened(b)
    assert {i["event"] for i in notifications.inbox(s, "bob")} == {"mention", "review_requested"}
    assert notifications.inbox(s, "ann") == []
    first = notifications.inbox(s, "bob")[0]
    assert notifications.mark_read(s, "bob", first["id"]) and not notifications.mark_read(s, "bob", "nope")
    assert first["id"] not in [i["id"] for i in notifications.inbox(s, "bob", unread_only=True)]
    assert len(notifications.inbox(s, "bob")) == 2
    assert git(b, "status", "--porcelain") == ""            # reading and marking read is personal: nothing to commit
    notifications.set_prefs(s, "bob", ["mention"], False)
    assert [i["event"] for i in notifications.inbox(s, "bob")] == ["mention"]


def old_layout(root, uid):
    base = root / ".groma"
    save_yaml(root / "comments" / f"{uid}.yaml", [
        {"uid": "c2", "text": "Second", "author": "bob", "created_at": "2026-01-02T00:00:00Z", "reply_to": "c1"},
        {"uid": "c1", "text": "First", "author": "ann", "created_at": "2026-01-01T00:00:00Z"}])
    save_yaml(base / "reviews.yaml", {"requests": [{"id": "r1", "uid": uid, "reviewer": "bob", "requested_by": "ann",
              "requested_at": "2026-01-01T00:00:00Z", "content_hash": "x", "version": "1.0.0", "status": "approved"}]})
    save_yaml(base / "filter_presets.yaml", [{"id": "My view/1", "label": "Mine"}])
    save_yaml(base / "notification_prefs.yaml", {"bob": {"events": ["mention"], "muted": True}})
    save_yaml(base / "inbox.yaml", {"items": [
        {"id": "i1", "to": "bob", "event": "status_changed", "uid": uid, "text": "moved", "at": "2026-01-01T00:00:00Z", "read": False},
        {"id": "i2", "to": "Ann B", "event": "mention", "uid": uid, "text": "hi", "at": "2026-01-01T00:00:00Z", "read": True}]})


def everything(s, uid):
    return (s.get_comments(uid), reviews.list_requests(s), s.list_filter_presets(), notifications.get_prefs(s, "bob"),
            notifications.inbox(s, "bob"), notifications.inbox(s, "Ann B"))


def test_the_old_files_read_the_same_before_and_after_req_migrate(repo_root):
    uid = an_item(opened(repo_root))["uid"]
    old_layout(repo_root, uid)
    before_files = sorted(p for p in repo_root.rglob("*.yaml"))
    before = everything(opened(repo_root), uid)
    assert [c["text"] for c in before[0]] == ["First", "Second"] and all(before)
    assert sorted(p for p in repo_root.rglob("*.yaml")) == before_files     # reading writes nothing
    run = CliRunner().invoke(cli, ["migrate", "--repo", str(repo_root)])
    assert run.exit_code == 0, run.output
    assert "files of their own: 7" in run.output
    assert everything(opened(repo_root), uid) == before
    for old in ("reviews.yaml", "filter_presets.yaml", "notification_prefs.yaml", "inbox.yaml"):
        assert not (repo_root / ".groma" / old).exists()
    assert "files of their own: 0" in CliRunner().invoke(cli, ["migrate", "--repo", str(repo_root)]).output


def test_an_old_file_that_cannot_be_read_is_never_thrown_away(tmp_path):
    old = tmp_path / "x.yaml"
    old.write_text("<<<<<<< HEAD\n- id: a\n=======\n", encoding="utf-8")
    records = RecordFolder(tmp_path / "x", "id", legacy=old)
    assert records.all() == []
    with pytest.raises(Exception):
        records.put({"id": "b"})
    assert old.exists()


def test_file_names_are_safe_and_do_not_collide():
    assert file_name("mine-1") == "mine-1"
    names = [file_name(k) for k in ("Bob", "bob", "a/b", "a.b", "../../etc/passwd", "con", "é", "x" * 200)]
    assert len(set(n.lower() for n in names)) == len(names)
    assert all(set(n) <= set("abcdefghijklmnopqrstuvwxyz0123456789-_") and len(n) < 70 and n != "con" for n in names)


def test_shared_repo_mode_reads_commit_links_from_the_history(clones):
    from groma.github_sync import commits_for
    a, _, uid = clones
    s = opened(a)
    item_id = s.update_requirement(uid, {"id": "FR-001"})["id"]
    git(a, "remote", "add", "origin", "git@github.com:acme/shop.git")
    git(a, "commit", "-q", "--allow-empty", "-m", f"Take cards\n\nFixes {item_id.lower()}")
    git(a, "commit", "-q", "--allow-empty", "-m", f"Something about {item_id}0")
    links = commits_for(s, uid)
    assert [link["message"] for link in links] == ["Take cards"]
    assert links[0]["url"].startswith("https://github.com/acme/shop/commit/") and links[0]["author"] == "T"
    assert commits_for(opened(a, "local"), uid) == []
