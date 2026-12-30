#!/usr/bin/env python3
"""Find recipes already here that may be the same dish, before writing another.

Looks at the title's words and, for a link, at the page each recipe credits.

    python3 -m tools.find_similar "Easy one-pan lasagna"
    python3 -m tools.find_similar https://example.com/lasagna/
"""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path

from tools.check_recipes import RECIPES_DIR, parse_front_matter, split_front_matter

# Words that praise or describe a recipe and never name the dish.
PRAISE = frozenset(
    """a an and the of with in for our my your best easy easiest ever perfect ultimate classic
    simple quick homemade favorite favourite super most delicious all time style recipe
    skillet sheet pan one pot slow cooker weeknight""".split()
)
CLOSE = 0.6  # share of the shorter title's words that must match


@dataclass(frozen=True)
class Known:
    path: str
    title: str
    source: str


def words(title: str) -> frozenset[str]:
    """The words that name a dish, singular: "The Best Banana Breads" is banana, bread."""
    found = re.findall(r"[a-z]+", title.lower().replace("’", "'").replace("'", ""))
    return frozenset(w[:-1] if len(w) > 3 and w.endswith("s") and w[-2] != "s" else w
                     for w in found if w not in PRAISE)  # fmt: skip


def page(url: str) -> str:
    """An address without what varies between copies of one link."""
    return re.sub(r"^https?://(www\.)?", "", url.strip()).split("?")[0].split("#")[0].rstrip("/")


def load(root: Path = RECIPES_DIR) -> list[Known]:
    out = []
    for path in sorted(root.rglob("*.cook")):
        lines, _, problems = split_front_matter(path.read_text(encoding="utf-8"), str(path))
        if problems:
            continue
        data, _ = parse_front_matter(lines, str(path))
        rel = path.relative_to(root).as_posix()
        out.append(Known(rel, str(data.get("title", path.stem)), str(data.get("source", ""))))
    return out


def similar(asked: str, known: list[Known]) -> list[Known]:
    """Recipes from the same page, or with a close title, closest first."""
    if re.match(r"https?://", asked):
        return [k for k in known if page(asked) in {page(u) for u in _links(k.source)}]
    mine = words(asked)
    scored = []
    for k in known:
        theirs = words(k.title)
        shared = len(mine & theirs)
        if shared and (score := shared / min(len(mine), len(theirs))) >= CLOSE:
            scored.append((-score, -shared, k.title, k))
    return [k for *_, k in sorted(scored, key=lambda s: s[:3])]


def _links(source: str) -> list[str]:
    return [u.rstrip(".,)") for u in re.findall(r"https?://\S+", source)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("asked", nargs="+", help="dish names or links, each quoted")
    args = parser.parse_args(argv)
    known = load()
    for asked in args.asked:
        found = similar(asked, known)
        print(f"{asked}: {'nothing like it' if not found else ''}".rstrip())
        for k in found[:5]:
            print(f"  {k.title}  ({k.path})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
