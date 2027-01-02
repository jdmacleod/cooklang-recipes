"""Commit accepted recipes on a branch of their own, and open their pull request.

They go in a separate worktree beside this repository, never in the checkout Kitchen ERP
reads. Accepting only commits. Sending them to GitHub is its own command, which a person
runs: `make recipes-pr`.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from tools.check_recipes import REPO_ROOT
from tools.clipper.draft import git

WORKTREE = REPO_ROOT.parent / "cooklang-recipes-clipped"
UNTRACKED = ("tools/denylist.txt", "tools/denylist.salt")  # the names scan needs both
CHANGED = re.compile(r"^-- *changed:.*$", re.MULTILINE | re.IGNORECASE)


class AcceptError(Exception):
    """Why a recipe wasn't committed, in words for a person."""


def _run(*args: str, cwd: Path) -> str:
    done = git(*args, cwd=cwd)
    if done.returncode:
        raise AcceptError((done.stdout + done.stderr).strip()[-1500:] or f"git {args[0]} failed")
    return done.stdout.strip()


def worktree(root: Path = REPO_ROOT, place: Path = WORKTREE) -> Path:
    """Where accepted recipes wait, made from the newest main when there is none."""
    if not (place / ".git").exists():
        _run("fetch", "--quiet", "origin", cwd=root)
        branch = f"add/clipped-{datetime.now():%Y-%m-%d-%H%M%S}"
        _run("worktree", "add", "--quiet", "-b", branch, str(place), "origin/main", cwd=root)
    for name in UNTRACKED:  # copied without reading them
        if (root / name).exists() and not (place / name).exists():
            shutil.copyfile(root / name, place / name)
    return place


def commit(text: str, folder: str, slug: str, title: str, place: Path) -> str:
    """Commit one recipe and return its path. The hooks run as for any other commit."""
    name = f"recipes/{folder}/{slug}.cook"
    target = place / name
    if target.exists():
        raise AcceptError(f"{folder}/{slug}.cook has already been accepted.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    try:
        _run("add", "--", name, cwd=place)
        _run("commit", "--quiet", "-m", f"Add {' '.join(title.split())}", "--", name, cwd=place)
    except AcceptError:
        git("rm", "--quiet", "--cached", "--force", "--", name, cwd=place)
        target.unlink(missing_ok=True)
        raise
    return name


def _field(text: str, name: str) -> str:
    found = re.search(rf"^{name}: *(.+)$", text, re.MULTILINE)
    return found[1].strip() if found else ""


def description(files: list[tuple[str, str]]) -> str:
    """The pull request's text: each recipe, its source and every amount changed."""
    lines = ["Recipes clipped and reviewed in the browser. Claude wrote the drafts.", ""]
    for name, text in files:
        lines.append(f"- **{_field(text, 'title')}** (`{name}`): {_field(text, 'source')}")
        lines += [f"  - {m.removeprefix('--').strip()}" for m in CHANGED.findall(text)]
    lines += ["", "🤖 Generated with [Claude Code](https://claude.com/claude-code)", ""]
    return "\n".join(lines)


def publish(root: Path = REPO_ROOT, place: Path = WORKTREE) -> int:
    """Push what was accepted and open one pull request for it."""
    if not (place / ".git").exists():
        print("Nothing has been accepted since the last pull request.")
        return 0
    if _run("status", "--porcelain", cwd=place):
        print(f"{place.name} has changes that aren't committed. Look there first.", file=sys.stderr)
        return 1
    names = _run("diff", "--name-only", "origin/main...HEAD", "--", "recipes", cwd=place).split("\n")
    files = [(n, (place / n).read_text(encoding="utf-8")) for n in names if n]
    if not files:
        print("Nothing has been accepted since the last pull request.")
        return 0
    branch = _run("branch", "--show-current", cwd=place)
    _run("push", "--quiet", "--set-upstream", "origin", branch, cwd=place)
    count = len(files)
    title = f"Add {_field(files[0][1], 'title')}" if count == 1 else f"Add {count} clipped recipes"
    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8") as body:
        body.write(description(files))
        body.flush()
        made = subprocess.run(
            ["gh", "pr", "create", "--base", "main", "--head", branch, "--title", title,
             "--body-file", body.name],
            cwd=place,
        )  # fmt: skip
    if made.returncode:
        return made.returncode
    # Pushed, so nothing is lost; the next accept starts from the newest main.
    for name in UNTRACKED:
        (place / name).unlink(missing_ok=True)
    _run("worktree", "remove", str(place), cwd=root)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(publish())
    except AcceptError as error:
        raise SystemExit(str(error)) from error
