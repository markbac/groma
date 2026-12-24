"""
groma.upstream
================
A server that shares a remote branch with people who work in clones (#354, ``server.upstream``).

Every ``interval`` seconds, and right after a commit, the server fetches the branch and fast-forwards to it, and
pushes its own commits: to the branch itself (``push: direct``) or to ``server/<branch>`` for a pull request
(``push: branch``).

When both sides have new commits the server cannot fast-forward. With ``push: direct`` it stops accepting changes
and says so until an administrator presses Sync, because putting the two together is a decision for a person. With
``push: branch`` that is the normal state while a pull request is open, so a merge without conflicts is made (and
reported), and only a conflict stops changes.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import threading
from typing import Any, Optional

from groma import sync
from groma.git_ops import has_conflicts, is_git_repo, remotes, run_git
from groma.modes import resolve_mode
from groma.models.config import UpstreamConfig

log = logging.getLogger(__name__)
IDLE = 30.0     # seconds between looks at the settings while no upstream is set


class Upstream:
    """Keeps ``store``'s checkout in step with its upstream. ``state`` is what the API and the UI show."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self.state: dict[str, Any] = {}
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._busy = threading.Lock()
        self._thread: Optional[threading.Thread] = None

    @property
    def config(self) -> Optional[UpstreamConfig]:
        if resolve_mode(self.store.config.mode) != "server":
            return None
        return self.store.config.server.upstream

    @property
    def paused(self) -> bool:
        return bool(self.config and self.state.get("paused"))

    def exclusive(self) -> threading.Lock:
        """Held during a round. Hold it for any other work that moves the branch (Sync)."""
        return self._busy

    # -- the thread ----------------------------------------------------------------------------------

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="groma-upstream", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=5)

    def wake(self) -> None:
        """Do a round soon: something was committed."""
        self._wake.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            self.tick()
            cfg = self.config
            self._wake.wait(cfg.interval if cfg else IDLE)

    # -- one round -----------------------------------------------------------------------------------

    def tick(self) -> dict[str, Any]:
        """Fetch, fast-forward and push once. Never raises: what went wrong is in the state."""
        cfg = self.config
        if cfg is None:
            self.state = {}
            return self.state
        with self._busy:
            state: dict[str, Any] = {"remote": cfg.remote, "branch": cfg.branch, "push": cfg.push, "paused": False,
                                     "level": "ok", "message": "", "pull_request": self.state.get("pull_request", "")}
            before = (self.state.get("level"), self.state.get("message"))
            try:
                self._round(cfg, state)
            except sync.SyncError as exc:
                state.update(level="error", message=str(exc), paused=state["paused"] or self._diverged_direct(cfg))
            except Exception as exc:
                log.exception("Upstream sync failed")
                state.update(level="error", message=f"Upstream sync failed: {exc}", paused=bool(self.state.get("paused")))
            self.state = state
            if state["level"] != "ok" and (state["level"], state["message"]) != before:
                log.warning("Upstream %s/%s: %s", cfg.remote, cfg.branch, state["message"])
            return state

    def _round(self, cfg: UpstreamConfig, state: dict[str, Any]) -> None:
        root = self.store.root
        if not is_git_repo(root) or cfg.remote not in remotes(root):
            raise sync.SyncError(f"server.upstream names the git remote '{cfg.remote}', which this repository does not have")
        if has_conflicts(root):
            raise sync.SyncError("The server's checkout has an unfinished merge: resolve it with git there")
        here = sync.status(root)["branch"]
        if here != cfg.branch:
            state.update(level="warning", message=f"On branch {here}, so {cfg.branch} is not kept in step with the remote")
            return
        ref = f"{cfg.remote}/{cfg.branch}"
        exists = sync.fetch_branch(root, cfg.remote, cfg.branch)
        with self.store.lock:
            if exists:
                if not sync.status(root)["upstream"]:
                    run_git(["branch", f"--set-upstream-to={ref}"], root)
                if not self._bring_in(cfg, ref, state):
                    return
            undo = self._finalise(cfg, exists)
        ahead = not exists or self._counts(ref)[0] > 0
        if not ahead:
            state["pull_request"] = ""
            return
        target = cfg.branch if cfg.push == "direct" else f"server/{cfg.branch}"
        try:
            sync.push_to(root, cfg.remote, target, own_branch=cfg.push == "branch")
        except sync.SyncError as exc:
            if undo:
                undo()
                self.store.load()
            if exc.code == "behind":    # somebody pushed since the fetch: the next round sees it
                self._wake.set()
                return
            if exc.code == "protected_branch":
                raise sync.SyncError(f"The remote does not accept pushes to {cfg.branch}: set server.upstream.push to "
                                     "'branch', so the server's changes go through a pull request") from exc
            raise
        if cfg.push == "branch":
            state["pull_request"] = state["pull_request"] or self._open_pull_request(cfg, target)
            state["message"] = (f"Changes made here are in the pull request {state['pull_request']}" if state["pull_request"]
                                else f"Changes made here are on {target}: open a pull request for them")

    def _counts(self, ref: str) -> tuple[int, int]:
        """How many commits only this checkout has, and only the remote branch has."""
        rc, out, _ = run_git(["rev-list", "--left-right", "--count", f"HEAD...{ref}"], self.store.root)
        ahead, behind = out.split() if rc == 0 else ("0", "0")
        return int(ahead), int(behind)

    def _bring_in(self, cfg: UpstreamConfig, ref: str, state: dict[str, Any]) -> bool:
        """Take the remote's new commits. False when that has to wait."""
        root = self.store.root
        ahead, behind = self._counts(ref)
        if not behind:
            return True
        if not ahead:
            command = ["merge", "--ff-only", ref]
        elif self._already_there(ref):
            command = ["reset", "--keep", ref]      # a squash merge: the remote has all of our changes
        elif cfg.push == "branch":
            command = self._merge_command(ref)
        else:
            state.update(paused=True, level="error", message=(
                f"The server and {ref} both have new commits ({ahead} here, {behind} there), so changes are paused. "
                "An administrator can bring them together with Sync."))
            return False
        rc, out, err = run_git(command, root)
        if rc == 0:
            self.store.load()
            if ahead and command[0] == "merge":
                log.warning("Merged %s into the server's changes without conflicts", ref)
            return True
        if has_conflicts(root):
            run_git(["merge", "--abort"], root)
            state.update(paused=True, level="error", message=(
                f"Changes on {ref} conflict with changes made on the server, so changes are paused. "
                "An administrator has to merge them in the server's checkout."))
            return False
        # Git changed nothing, because an item edited here and not committed yet also changed there.
        state.update(level="warning", message=(
            f"{ref} has {behind} new commit(s) that touch items with uncommitted changes here: commit or discard those"))
        log.info("git %s: %s", command[0], (err or out)[:500])
        return False

    def _merge_command(self, ref: str) -> list[str]:
        from groma.identity import tool_identity
        from groma.merge import driver_command, install
        from groma.signing import commit_args
        install(self.store.root, driver_command(), attributes=False)
        me = tool_identity(self.store.config)
        sign = [*commit_args(self.store.root, server=True)] if self.store.config.git.sign_commits else []
        return ["-c", f"user.name={me.name}", "-c", f"user.email={me.email}", *sign, "merge", "--no-edit",
                *(["-S"] if sign else []), ref]

    def _already_there(self, ref: str) -> bool:
        """Would merging our commits into ``ref`` change nothing? Then the remote has them, in other commits."""
        rc, tree, _ = run_git(["merge-tree", "--write-tree", ref, "HEAD"], self.store.root)
        rc2, theirs, _ = run_git(["rev-parse", f"{ref}^{{tree}}"], self.store.root)
        return rc == 0 and rc2 == 0 and tree.splitlines()[:1] == [theirs]

    def _finalise(self, cfg: UpstreamConfig, exists: bool) -> Any:
        """Give new items their final IDs before they are pushed, as `req sync` does. In a pull request the CI
        workflow does it after the merge."""
        from groma.ids import strategy
        if cfg.push != "direct" or strategy(self.store.config) != "provisional":
            return None
        return sync.finalise_ids(self.store, server=True).get("_undo")

    def _diverged_direct(self, cfg: UpstreamConfig) -> bool:
        ahead, behind = self._counts(f"{cfg.remote}/{cfg.branch}")
        return cfg.push == "direct" and ahead > 0 and behind > 0

    def _open_pull_request(self, cfg: UpstreamConfig, head: str) -> str:
        """The address of the pull request for the server's branch, opened with GitHub's ``gh`` when it is there."""
        gh = shutil.which("gh")
        if not gh:
            return ""
        def run(*args: str) -> str:
            res = subprocess.run([gh, "pr", *args], cwd=self.store.root, capture_output=True, text=True,
                                 encoding="utf-8", errors="replace", timeout=60)
            return res.stdout.strip().splitlines()[-1] if res.returncode == 0 and res.stdout.strip() else ""
        try:
            return run("list", "--head", head, "--base", cfg.branch, "--state", "open", "--json", "url", "-q", ".[0].url") \
                or run("create", "--head", head, "--base", cfg.branch, "--title", "Changes made on the Groma server",
                       "--body", "Opened by the Groma server. It adds later changes made there until this is merged.")
        except (OSError, subprocess.SubprocessError) as exc:
            log.warning("Could not open a pull request: %s", exc)
            return ""
