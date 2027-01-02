"""Turn what a browser sends, or what someone pastes, into one source text.

The text is the publisher's. It stays in the inbox beside this repository, and it is
what the finished recipe is checked against (tools/compare_source.py).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from tools.compare_source import _INGREDIENTS, _METHOD
from tools.fetch_source import _clean, blocks_text

# What follows the method on a recipe page. Everything from the first of these goes.
_AFTER = re.compile(
    r"^\W*(?:nutrition\b.{0,30}|(?:\d+ )?(?:comments?|reviews?|ratings?)\b.{0,20}|you may also like.*"
    r"|(?:more|related|similar) .{0,20}recipes.*|did you make this.*|leave a (?:comment|reply|review).*"
    r"|rate this recipe.*|share (?:this|on).*|(?:newsletter|subscribe|sign up)\b.{0,60}|advertisement|print recipe|email recipe|related)$",
    re.IGNORECASE,
)
SITES = {
    "americastestkitchen.com": "America's Test Kitchen", "cooking.nytimes.com": "NYT Cooking",
    "foodandwine.com": "Food & Wine", "kingarthurbaking.com": "King Arthur Baking",
    "natashaskitchen.com": "Natasha's Kitchen", "saveur.com": "Saveur",
    "smittenkitchen.com": "Smitten Kitchen", "sunset.com": "Sunset",
    "thekitchn.com": "The Kitchn", "washingtonpost.com": "The Washington Post",
}  # fmt: skip


@dataclass(frozen=True)
class Source:
    title: str
    author: str
    site: str
    url: str
    text: str

    @property
    def missing(self) -> str | None:
        """What the text lacks before a recipe can be written from it."""
        lines = self.text.splitlines()
        listed = next((i for i, x in enumerate(lines) if _INGREDIENTS.match(x)), None)
        method = next((i for i, x in enumerate(lines) if _METHOD.match(x)), None)
        if listed is None:
            return 'There is no "Ingredients" line. Put one above the ingredient list.'
        if method is None:
            return 'There is no "Instructions" line. Put one above the steps.'
        if not any(x.strip() for x in lines[method + 1 :]):
            return "There are no steps. Open the page signed in and clip it again, or paste them."
        return None

    @property
    def credit(self) -> str:
        """The `source:` line. It is never written by the model."""
        if not (self.url or self.author or self.site):
            return ""
        title = self.title
        if self.site:  # pages end their title with the site's name
            title = re.sub(rf"\s+[|–—-]\s+{re.escape(self.site)}$", "", title, flags=re.IGNORECASE)
        name = f"{title} by {self.author}" if self.author else title
        return ", ".join(filter(None, [name, self.site, self.url]))


def address(url: object) -> str:
    """A page's https address without tracking, or nothing."""
    parts = urlsplit(str(url or "").strip())
    if parts.scheme not in ("https", "http") or not parts.hostname or re.search(r"\s", parts.geturl()):
        return ""
    return f"https://{parts.netloc.rpartition('@')[2]}{parts.path}"


def site_name(url: str, given: object = "") -> str:
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    return SITES.get(host) or _clean(given or "")[:80] or host


# A line that reads as an ingredient, for a page that doesn't head its list.
_LISTED = re.compile(r"^\W*(?:\d|[¼½¾⅓⅔⅛⅜⅝⅞]|(?:a|heaping|scant|pinch|about|kosher|salt)\b).{1,140}(?<![.!?])$", re.I)
# What some pages print between the list and the steps.
_ASIDE = re.compile(r"^(?:[Bb][Yy] [A-Z]|(?i:published|updated|posted|photo)\b|.{200,})")


def _head(lines: list[str]) -> list[str]:
    """Put in the two headings when the page has neither: three or more lines in a row
    that read as ingredients are the list, and what follows them is the method."""
    if any(_INGREDIENTS.match(x) for x in lines):
        return lines
    start = 0
    while start < len(lines):
        end = start
        while end < len(lines) and _LISTED.match(lines[end]):
            end += 1
        if end - start >= 3:
            return ["Ingredients", *lines[start:end], "Instructions", *lines[end:]]
        start = end + 1
    return lines


def trim(text: str) -> str:
    """A page's visible text from its ingredients to the end of its method."""
    lines = _head([x for raw in text.splitlines() if (x := " ".join(raw.split()))])
    start = next((i for i, x in enumerate(lines) if _INGREDIENTS.match(x)), 0)
    lines = lines[start:]
    method = next((i for i, x in enumerate(lines) if _METHOD.match(x)), len(lines))
    end = next((i for i, x in enumerate(lines) if i > method and _AFTER.match(x)), len(lines))
    if method < len(lines):
        aside = next((i for i, x in enumerate(lines[:method]) if _ASIDE.match(x)), method)
        return "\n".join(lines[:aside] + lines[method:end])
    return "\n".join(lines[:end])


def _field(text: str, name: str) -> str:
    found = re.search(rf"^{name}: *(.+)$", text, re.MULTILINE)
    return found[1].strip() if found else ""


def _byline(text: str) -> str:
    """Who wrote it: a line saying so, above the ingredients."""
    head = re.split(r"^\W*ingredients\b", text, maxsplit=1, flags=re.IGNORECASE | re.MULTILINE)[0]
    found = re.search(r"^(?:recipe )?by:? +([^\n\d]{3,60})$", head, re.MULTILINE | re.IGNORECASE)
    return _field(text, "Author") or (_clean(found[1]) if found else "")


def _makes(shown: str) -> str:
    """How much it makes, when the page says so on a line of its own."""
    found = re.search(r"^\W*((?:makes|serves|yields?|servings?)\b[^\n]{1,80})$", shown, re.M | re.I)
    return f"Yield: {_clean(found[1])}\n" if found else ""


def from_page(payload: dict) -> Source:
    """A page the bookmark sent: its recipe data when complete, otherwise its text."""
    url = address(payload.get("canonical_url")) or address(payload.get("page_url"))
    blocks = [str(b) for b in (payload.get("structured_data") or [])[:20]]
    site = site_name(url, payload.get("site"))
    title = _clean(payload.get("title") or "")[:200]
    picked = str(payload.get("selected") or "").strip()
    if picked:  # what a person selected is what they meant
        return Source(title, _byline(picked), site, url, f"{title}\nLink: {url}\n{_makes(picked)}\n{trim(picked)}\n")
    if text := blocks_text(blocks, url):
        return Source(text.splitlines()[0] or title, _field(text, "Author"), site, url, text)
    shown = str(payload.get("text") or "")
    body = trim(shown)
    return Source(title, _byline(shown), site, url, f"{title}\nLink: {url}\n{_makes(shown)}\n{body}\n")


def from_text(text: str, url: str = "") -> Source:
    """Pasted text, or a file tools/fetch_source.py saved. Its first line is the title."""
    text = text.replace("\r\n", "\n").strip()
    url = address(url) or address(_field(text, "Link"))
    title = _clean(text.splitlines()[0] if text else "")[:200]
    return Source(title, _byline(text), site_name(url) if url else "", url, text + "\n")
