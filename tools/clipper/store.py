"""The clips waiting to become recipes, kept as files in the inbox beside this repository.

One folder a clip: what the page said, the draft, and where it has got to. Nothing here
is ever committed. One thread writes the drafts, one at a time, and picks up after a
restart whatever it had not finished.
"""

from __future__ import annotations

import json
import os
import queue
import re
import secrets
import threading
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from tools.clipper import accept, draft
from tools.clipper.claude import ClaudeError
from tools.clipper.page import Source
from tools.fetch_source import INBOX

CLIPS = INBOX / "clips"
ID = re.compile(r"\d{8}-\d{6}-[0-9a-f]{6}")
OPEN = ("waiting", "drafting", "ready", "stuck")


class NotNow(Exception):
    """What was asked doesn't fit where the clip is, in words for a person."""


class Store:
    def __init__(
        self,
        folder: Path = CLIPS,
        *,
        write: Callable[..., draft.Draft] = draft.write,
        house: Callable[[], draft.House] = draft.House.read,
        worktree: Callable[[], Path] = accept.worktree,
    ) -> None:
        self.folder, self.write, self.house, self.worktree = folder, write, house, worktree
        self.lock = threading.RLock()
        self.accepting = threading.Lock()
        self.work: queue.Queue[str] = queue.Queue()
        folder.mkdir(parents=True, exist_ok=True)

    # --- files

    def _path(self, clip_id: str) -> Path:
        if not ID.fullmatch(clip_id) or not (self.folder / clip_id / "clip.json").exists():
            raise KeyError(clip_id)
        return self.folder / clip_id / "clip.json"

    def get(self, clip_id: str) -> dict:
        with self.lock:
            return json.loads(self._path(clip_id).read_text(encoding="utf-8"))

    def _save(self, clip: dict) -> dict:
        path = self.folder / clip["id"] / "clip.json"
        path.parent.mkdir(exist_ok=True)
        fresh = path.with_suffix(".new")
        fresh.write_text(json.dumps(clip, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(fresh, path)
        return clip

    def _change(self, clip_id: str, allowed: tuple[str, ...], **values) -> dict:
        with self.lock:
            clip = self.get(clip_id)
            if clip["status"] not in allowed:
                raise NotNow(f"This recipe is {clip['status']}, so that can't be done now.")
            return self._save(clip | values)

    def all(self) -> list[dict]:
        """Every clip without its long texts, newest first."""
        out = []
        for path in sorted(self.folder.glob("*/clip.json"), reverse=True):
            clip = self.get(path.parent.name)
            out.append({k: clip[k] for k in ("id", "status", "error")} | {
                "title": clip["title"], "site": clip["source"]["site"]})  # fmt: skip
        return out

    # --- what a person does

    def add(self, source: Source) -> dict:
        now = datetime.now(UTC)
        clip = {
            "id": f"{now:%Y%m%d-%H%M%S}-{secrets.token_hex(3)}", "title": source.title or "Untitled",
            "status": "waiting", "error": "", "note": "", "source": asdict(source), "text": "",
            "folder": "", "slug": "", "unsure": [], "first": "", "path": "",
        }  # fmt: skip
        if source.missing:
            clip |= {"status": "stuck", "error": source.missing}
        with self.lock:
            self._save(clip)
        if clip["status"] == "waiting":
            self.work.put(clip["id"])
        return clip

    def again(self, clip_id: str, source_text: str | None, note: str) -> dict:
        """Write it afresh, from a source someone trimmed or with something they asked for."""
        source = self.get(clip_id)["source"]
        if source_text is not None and source_text.strip():
            source["text"] = source_text.strip() + "\n"
        if missing := Source(**source).missing:
            return self._change(clip_id, ("ready", "stuck"), source=source, status="stuck", error=missing)
        clip = self._change(
            clip_id, ("ready", "stuck"), source=source, note=note[:2000], status="waiting", error=""
        )
        self.work.put(clip_id)
        return clip

    def keep(self, clip_id: str, text: str, folder: str, slug: str) -> dict:
        """Save an edit and say what the checks make of it."""
        clip = self._change(clip_id, ("ready",), text=text, folder=folder, slug=slug)
        return clip | {"review": self.review(clip)}

    def review(self, clip: dict) -> dict | None:
        if clip["status"] != "ready":
            return None
        source = Source(**clip["source"])
        return draft.review(clip["text"], clip["folder"], clip["slug"], source, self.house())

    def discard(self, clip_id: str) -> dict:
        return self._change(clip_id, ("waiting", "ready", "stuck"), status="discarded")

    def accept(self, clip_id: str) -> dict:
        """Commit it, once nothing stands against it."""
        with self.accepting:
            clip = self.get(clip_id)
            if clip["status"] != "ready":
                raise NotNow(f"This recipe is {clip['status']}, so it can't be accepted now.")
            if found := self.review(clip)["problems"]:
                raise NotNow("The checks found something: " + "; ".join(found))
            title = accept._field(clip["text"], "title") or clip["title"]
            path = accept.commit(clip["text"], clip["folder"], clip["slug"], title, self.worktree())
            return self._change(clip_id, ("ready",), status="accepted", path=path, title=title)

    # --- the thread that writes

    def resume(self) -> None:
        for clip in reversed(self.all()):
            if clip["status"] in ("waiting", "drafting"):
                with self.lock:
                    self._save(self.get(clip["id"]) | {"status": "waiting"})
                self.work.put(clip["id"])

    def one(self, clip_id: str) -> None:
        try:
            clip = self._change(clip_id, ("waiting",), status="drafting")
        except (NotNow, KeyError):
            return  # discarded while it waited
        try:
            made = self.write(Source(**clip["source"]), self.house(), clip["note"])
        except ClaudeError as error:
            self._change(clip_id, ("drafting",), status="stuck", error=str(error))
        except Exception as error:  # one bad page must not stop the rest
            self._change(clip_id, ("drafting",), status="stuck", error=f"Something broke: {error!r}"[:400])
        else:
            self._change(
                clip_id, ("drafting",), status="ready", error="", text=made.text, first=made.text,
                folder=made.folder, slug=made.slug, unsure=made.unsure,
                title=accept._field(made.text, "title") or clip["title"],
            )  # fmt: skip

    def run(self) -> None:
        while True:
            self.one(self.work.get())
