#!/usr/bin/env python3
"""Compare a recipe with the text it was written from: wording and numbers.

A recipe from a book or a website is rewritten here before it is committed (see
CONTRIBUTING.md). Two things go wrong when that is done quickly: a sentence comes
through as the publisher wrote it, and a number changes that should not have. This
checks both, so a reviewer can read for sense instead of line by line.

- **Wording.** No run of eight or more words may be the same as the source's.
- **Numbers.** Every ingredient amount, temperature and time in the recipe must be in
  the source, and every one in the source must be accounted for. A source that gives
  one amount twice ("1 cup (120 g)") is satisfied by either.

A deliberate change is said on a comment line, with both numbers, and then passes:

    -- changed: 200 g sugar, not 300 g

The source text is never committed. It is a plain text file or a clipped `.cook`,
kept outside the repository, in ../cooklang-recipes-inbox/.

    python3 -m tools.compare_source RECIPE.cook SOURCE.txt
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from tools.check_recipes import COOKWARE, INGREDIENT, TIMER, split_front_matter

RUN = 8  # words in a row that count as copied
TOLERANCE = Fraction(3, 100)  # 1 oz written as 28 g is the same amount

_VULGAR = {
    "½": "1/2", "⅓": "1/3", "⅔": "2/3", "¼": "1/4", "¾": "3/4", "⅕": "1/5", "⅙": "1/6",
    "⅛": "1/8", "⅜": "3/8", "⅝": "5/8", "⅞": "7/8",
}  # fmt: skip

# unit: (what it measures, how many of that dimension's base unit)
_UNITS: dict[str, tuple[str, Fraction]] = {}


def _unit(dimension: str, factor: str, *names: str) -> None:
    for name in names:
        _UNITS[name] = (dimension, Fraction(factor))


_unit("mass", "1", "g", "gram", "grams", "gr")
_unit("mass", "1000", "kg", "kilogram", "kilograms", "kilo", "kilos")
_unit("mass", "28.35", "oz", "ounce", "ounces")
_unit("mass", "453.6", "lb", "lbs", "pound", "pounds")
_unit("volume", "1", "ml", "milliliter", "milliliters", "millilitre", "millilitres")
_unit("volume", "1000", "l", "liter", "liters", "litre", "litres")
_unit("volume", "4.929", "tsp", "tsps", "teaspoon", "teaspoons")
_unit("volume", "14.787", "tbsp", "tbsps", "tablespoon", "tablespoons")
_unit("volume", "29.574", "fl oz", "fl_oz", "fluid ounce", "fluid ounces")
_unit("volume", "236.59", "cup", "cups")
_unit("volume", "473.18", "pint", "pints")
_unit("volume", "946.35", "quart", "quarts", "qt")
_unit("time", "1", "second", "seconds", "sec", "secs")
_unit("time", "60", "minute", "minutes", "min", "mins")
_unit("time", "3600", "hour", "hours", "hr", "hrs")
_unit("time", "86400", "day", "days")
_unit("fahrenheit", "1", "°f", "degrees f", "degrees fahrenheit", "f", "degrees")
_unit("celsius", "1", "°c", "degrees c", "degrees celsius", "c")

_NUMBER = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)"
_NAMES = "|".join(sorted(map(re.escape, _UNITS), key=len, reverse=True))
_AMOUNT = re.compile(
    rf"(?<![\w.])(?<!\d/)(?P<low>{_NUMBER})(?:-?\s*(?:-|–|to|or)\s*(?P<high>{_NUMBER}))?"
    rf"[\s-]*(?:more\s+)?(?P<unit>{_NAMES})?(?!\w)",
    re.IGNORECASE,
)
_LONG = re.compile(r"\b(\d+) (?:hours?|hr)(?:,? and|,)? (\d+) min(?:ute)?s?\b", re.IGNORECASE)
# "6 hours, or up to 8" and "4 hours, or preferably 8": the second number shares the unit.
_LATER = re.compile(
    rf"({_NUMBER}) ({_NAMES}),? or (?:up to|preferably) ({_NUMBER})(?=\s*(?:[.;,)]|$))",
    re.IGNORECASE,
)
_CHANGED = re.compile(r"^\s*--\s*changed:(?P<what>.*)$", re.IGNORECASE | re.MULTILINE)
_COMMENT = re.compile(r"--.*$|\[-.*?-\]", re.MULTILINE)
_WORD = re.compile(r"[a-z]+(?:'[a-z]+)?|\d+")

_INGREDIENTS = re.compile(r"^\W*ingredients\b.{0,20}$", re.IGNORECASE)
_METHOD = re.compile(
    r"^\W*(instructions|directions|method|steps|preparation)\b.{0,20}$", re.IGNORECASE
)


@dataclass(frozen=True)
class Amount:
    dimension: str  # "count" for a bare number
    size: Fraction
    text: str

    @property
    def ounces(self) -> Fraction | None:
        """How many ounces, for an amount written in ounces of either kind."""
        if not re.search(r"\b(?:fl[ _])?(?:oz|ounces?)$", self.text, re.IGNORECASE):
            return None
        return self.size / _UNITS["oz" if self.dimension == "mass" else "fl oz"][1]

    def same(self, other: Amount) -> bool:
        mine, its = self.size, other.size
        if {self.dimension, other.dimension} == {"mass", "volume"} and self.ounces == other.ounces:
            return self.ounces is not None  # a cocktail's "2 oz" is written 2 fl_oz here
        if self.dimension != other.dimension:
            return False
        high = max(mine, its)
        return high == 0 or abs(mine - its) / high <= TOLERANCE


@dataclass
class Text:
    """One side: its words in order, and its amounts, grouped as the source gives them.
    A group is one ingredient line, or one step's times or temperatures."""

    words: list[str]
    ingredients: list[list[Amount]] = field(default_factory=list)
    steps: list[list[Amount]] = field(default_factory=list)
    # An ingredient added in two goes: "4 tbsp" and "2 tbsp" are the source's 6.
    totals: list[Amount] = field(default_factory=list)
    parts: dict[str, list[Amount]] = field(default_factory=dict)
    loose: list[Amount] = field(default_factory=list)  # said in passing: "save 1 cup of water"

    def all(self) -> list[Amount]:
        return [a for group in (*self.ingredients, *self.steps) for a in group]


def _number(text: str) -> Fraction:
    return sum((Fraction(part) for part in text.split()), Fraction(0))


def _plain(text: str) -> str:
    for sign, written in _VULGAR.items():
        text = re.sub(rf"(?<=\d)\s*{sign}", f" {written}", text).replace(sign, written)
    text = text.replace("⁄", "/").replace("’", "'").replace("˚", "°").replace("\u030a", "°").replace("\xad", "")
    text = _LATER.sub(r"\1 to \3 \2", text)
    return _LONG.sub(lambda m: f"{int(m[1]) * 60 + int(m[2])} minutes", text)


def amounts(text: str) -> list[Amount]:
    """Every amount in a piece of text; a range gives both its ends."""
    out: list[Amount] = []
    for m in _AMOUNT.finditer(_plain(text)):
        dimension, factor = _UNITS.get((m["unit"] or "").lower(), ("count", Fraction(1)))
        if (m["unit"] or "").lower() == "degrees" and _number(m["low"]) <= 90:
            continue  # a quarter turn, not a temperature
        for end in (m["low"], m["high"]):
            if end and not re.search(r"/0+$", end):
                out.append(Amount(dimension, _number(end) * factor, m[0].strip()))
    return out


def _words(text: str) -> list[str]:
    return _WORD.findall(_plain(text).lower())


def _measured(text: str) -> list[list[Amount]]:
    """A step's times, and its temperatures: each kind is one group per sentence."""
    out = []
    for sentence in re.split(r"(?<=[.;!?])\s+|\n", text):
        found = amounts(sentence)
        out.append([a for a in found if a.dimension == "time"])
        out.append([a for a in found if a.dimension in ("fahrenheit", "celsius")])
    return [group for group in out if group]


def _token(m: re.Match[str]) -> str:
    return m.groupdict().get("bare") or (m["name"] or "").strip()


def read_cook(text: str, name: str = "") -> Text:
    _, start, _ = split_front_matter(text, name)
    body = _COMMENT.sub("", "\n".join(text.splitlines()[max(start - 1, 0) :]))
    ingredients = []
    sums: dict[tuple[str, str], Fraction] = {}
    parts: dict[str, list[Amount]] = {}
    for m in INGREDIENT.finditer(body):
        body_text = (m.groupdict().get("body") or "").replace("%", " ").replace("|", " ")
        note = re.match(r"\(([^)]*)\)", body[m.end() :])
        if found := amounts(f"{body_text} ; {note[1] if note else ''}"):
            ingredients.append(found)
        for a in amounts(body_text)[:1]:
            key = (_token(m).lower(), a.dimension)
            sums[key] = sums.get(key, Fraction(0)) + a.size
            parts.setdefault(key[0], []).append(a)
    totals = [Amount(dimension, size, name) for (name, dimension), size in sums.items()]
    timed = TIMER.sub(lambda m: m["body"].replace("%", " "), body)
    steps = _measured(COOKWARE.sub(_token, INGREDIENT.sub(_token, timed)))
    words = _words(COOKWARE.sub(_token, INGREDIENT.sub(_token, TIMER.sub("", body))))
    return Text(words, ingredients, steps, totals, parts, amounts(TIMER.sub("", body)))


def read_plain(text: str) -> Text:
    """A page's text. Under an "Ingredients" heading each line is one ingredient; without
    one, only the times and temperatures can be told apart."""
    listed, rest, inside = [], [], False
    lines = text.splitlines()
    # Above the ingredients are the page's own title, yield and total time.
    start = next((i for i, line in enumerate(lines) if _INGREDIENTS.match(line)), 0)
    for line in lines[start:]:
        if _INGREDIENTS.match(line):
            inside = True
        elif _METHOD.match(line):
            inside = False
        elif inside:
            listed.append(line)
        else:
            rest.append(line)
    out = Text(_words(text), [a for line in listed if (a := amounts(line))])
    out.steps = _measured("\n".join(rest))
    return out


def copied(recipe: list[str], source: list[str]) -> list[str]:
    """Every run of RUN or more words the two share, each at its longest."""
    known = {tuple(source[i : i + RUN]) for i in range(len(source) - RUN + 1)}
    out, i = [], 0
    while i + RUN <= len(recipe):
        if tuple(recipe[i : i + RUN]) not in known:
            i += 1
            continue
        end = i + RUN
        while tuple(recipe[end - RUN + 1 : end + 1]) in known and end < len(recipe):
            end += 1
        out.append(" ".join(recipe[i:end]))
        i = end
    return out


def _part(amount: Amount, recipe: Text, theirs: list[Amount]) -> bool:
    """Whether this is part of an ingredient whose whole amount the source gives."""
    return any(
        amount.dimension == whole.dimension
        and amount.size < whole.size
        and amount in recipe.parts.get(whole.text, [])
        and any(whole.same(other) for other in theirs)
        for whole in recipe.totals
    )


def compare(recipe_text: str, source_text: str, *, source_is_cook: bool) -> list[str]:
    recipe = read_cook(recipe_text)
    source = read_cook(source_text) if source_is_cook else read_plain(source_text)
    problems = [f'copied wording: "{run}"' for run in copied(recipe.words, source.words)]
    if not source.ingredients:
        problems.append('the source has no ingredient list; give it an "Ingredients" heading')

    said = amounts(" ; ".join(m["what"] for m in _CHANGED.finditer(recipe_text)))
    # A page may give an amount anywhere, so the recipe's are looked for in all of it.
    theirs = source.all() + (amounts(source_text) if not source_is_cook else []) + said
    ours = recipe.all() + recipe.totals + recipe.loose + said

    def known(amount: Amount, among: list[Amount]) -> bool:
        return any(amount.same(other) for other in among)

    for kind, groups in (("ingredient", recipe.ingredients), ("step", recipe.steps)):
        for group in groups:
            for a in group:
                if not known(a, theirs) and not (kind == "ingredient" and _part(a, recipe, theirs)):
                    problems.append(f"{kind} amount not in the source: {a.text}")
    for kind, groups in (("ingredient", source.ingredients), ("step", source.steps)):
        for group in groups:
            if not any(known(a, ours) for a in group):
                texts = ", ".join(dict.fromkeys(a.text for a in group))
                problems.append(f"{kind} amount missing from the recipe: {texts}")
    return list(dict.fromkeys(problems))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("recipe", type=Path)
    parser.add_argument("source", type=Path)
    args = parser.parse_args(argv)
    problems = compare(
        args.recipe.read_text(encoding="utf-8"),
        args.source.read_text(encoding="utf-8", errors="replace"),
        source_is_cook=args.source.suffix == ".cook",
    )
    for problem in problems:
        print(f"{args.recipe.name}: {problem}", file=sys.stderr)
    if problems:
        return 1
    print(f"compare_source: {args.recipe.name} OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
