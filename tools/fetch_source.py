#!/usr/bin/env python3
"""Save a recipe page's own ingredients and steps as text, to write from and check against.

Most recipe sites describe each recipe in the page as schema.org data, which gives the
exact ingredient lines and steps without the story, the adverts or the comments. This
reads the page once, says plainly what it is, and saves that text in the inbox beside
this repository. The text is the publisher's: it is never committed.

A site that refuses is left alone. Open the page and clip it instead (README.md).

    python3 -m tools.fetch_source https://example.com/oat-loaf/ harbour-oat-loaf
"""

from __future__ import annotations

import argparse
import html
import http.client
import json
import re
import sys
import urllib.request
from pathlib import Path

INBOX = Path(__file__).resolve().parent.parent.parent / "cooklang-recipes-inbox"
AGENT = "recipe-text-reader/1.0"  # says what it is, and nothing about whose it is
LIMIT = 8_000_000  # bytes; a recipe page is far smaller
_SCRIPT = re.compile(
    r"<script[^>]*type=[\"']?application/ld\+json[\"']?[^>]*>(.*?)</script>", re.S | re.I
)


def _clean(text: object) -> str:
    """One line of plain text: no tags, entities or odd spaces."""
    bare = re.sub(r"<[^>]+>", " ", html.unescape(str(text)))
    return " ".join(html.unescape(bare).split())


def _walk(node: object):
    if isinstance(node, list):
        for item in node:
            yield from _walk(item)
    elif isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)


def _is_recipe(node: dict) -> bool:
    kind = node.get("@type")
    return "Recipe" in (kind if isinstance(kind, list) else [kind])


def _steps(node: object) -> list[str]:
    """Steps as sites write them: text, a list, or sections holding lists."""
    if isinstance(node, str):
        parts = re.split(r"</(?:p|li)>|<br\s*/?>|\n", node)
        return [s for part in parts if (s := _clean(part))]
    if isinstance(node, list):
        return [s for item in node for s in _steps(item)]
    if isinstance(node, dict):
        if "itemListElement" in node:
            name = _clean(node.get("name", ""))
            return ([f"{name}:"] if name else []) + _steps(node["itemListElement"])
        return _steps(node.get("text") or node.get("name") or "")
    return []


def recipe_text(page: str, url: str) -> str | None:
    """The page's recipe as text for compare_source, or None when it describes none."""
    return blocks_text(_SCRIPT.findall(page), url)


def blocks_text(blocks: list[str], url: str) -> str | None:
    """The same, from the page's structured-data blocks alone."""
    for block in blocks:
        try:
            data = json.loads(block, strict=False)
        except ValueError:
            continue
        for node in _walk(data):
            if not _is_recipe(node):
                continue
            ingredients = [_clean(i) for i in node.get("recipeIngredient") or []]
            steps = _steps(node.get("recipeInstructions"))
            if not ingredients or not steps:
                continue
            author = [_clean(a.get("name", "")) for a in _walk(node.get("author"))]
            serves = node.get("recipeYield") or ""
            serves = serves[-1] if isinstance(serves, list) and serves else serves
            head = [
                _clean(node.get("name", "")),
                f"Author: {', '.join(filter(None, author))}",
                f"Link: {url}",
                f"Yield: {_clean(serves)}",
            ]
            return "\n".join([*head, "", "Ingredients", *ingredients, "", "Instructions", *steps, ""])
    return None


_MARKED = re.compile(
    r"<(li|p|span|div)\b[^>]*class=[\"'](?:[^\"']*\s)?(?:p-)?ingredient(?:\s[^\"']*)?[\"'][^>]*>(.*?)</\1>",
    re.S | re.I,
)
AFTER = 40  # lines of the page kept after the ingredients


def marked_text(page: str, url: str) -> str | None:
    """For a page with no recipe data that marks each ingredient line: those lines, then
    the page's text after them, which a person or Claude trims to the method."""
    page = re.sub(r"<(script|style|noscript)\b.*?</\1>", "", page, flags=re.S | re.I)
    found = list(_MARKED.finditer(page))
    lines, end = [], 0
    for m in found:
        line = _clean(m[2])
        if lines and line == lines[0]:  # the page prints its list a second time
            break
        if line:
            lines.append(line)
            end = m.end()
    if len(lines) < 2:
        return None
    rest = re.sub(r"</?(?:p|li|br|h\d|div|ul|ol|section)\b[^>]*>", "\n", page[end:], flags=re.I)
    after = [t for part in rest.split("\n") if (t := _clean(part))][:AFTER]
    title = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
    head = [_clean(title[1]) if title else "", f"Link: {url}"]
    return "\n".join([*head, "", "Ingredients", *lines, "", "Instructions", *after, ""])


class FetchError(Exception):
    """Why a page gave no recipe, in words for a person."""


def fetch(url: str) -> tuple[str, bool]:
    """The recipe on a page, read once, and whether text after the method needs trimming."""
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            page = reply.read(LIMIT).decode(reply.headers.get_content_charset() or "utf-8", "replace")
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise FetchError(f"{url}: {error}. Don't retry: clip the page instead.") from error
    if text := recipe_text(page, url):
        return text, False
    if text := marked_text(page, url):
        return text, True
    raise FetchError(f"{url}: found no complete recipe on the page; clip it.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("url")
    parser.add_argument("name", help="the recipe's file name, without .cook")
    args = parser.parse_args(argv)
    if not args.url.startswith("https://") or not re.fullmatch(r"[a-z0-9-]+", args.name):
        parser.error("give an https link and a kebab-case name")
    try:
        text, trim = fetch(args.url)
    except FetchError as error:
        print(error, file=sys.stderr)
        return 1
    INBOX.mkdir(exist_ok=True)
    out = INBOX / f"{args.name}.txt"
    out.write_text(text, encoding="utf-8")
    print(f"saved ../{INBOX.name}/{out.name}{' (trim what follows the method)' if trim else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
