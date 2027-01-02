# cooklang-recipes

[![Checks](https://github.com/jdmacleod/cooklang-recipes/actions/workflows/checks.yml/badge.svg)](https://github.com/jdmacleod/cooklang-recipes/actions/workflows/checks.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Plain-text recipes in [Cooklang](https://cooklang.org), laid out the way
[Kitchen ERP](https://github.com/jdmacleod/kitchen-erp) expects to find them.

This is a household's real recipe collection, published on purpose. Everything
under `recipes/` is meant to be read, cooked, and copied — that is what the MIT
licence is for.

Two things it deliberately does not carry. **Other people's details**: names of
relatives and friends, contact details, addresses. Publishing your own cooking is
your call; publishing somebody else's name is not. And **anything you would
rather keep**, which goes in `private/` — gitignored, refused by a commit hook,
and still indexed by Kitchen ERP exactly like a published recipe. Read
[`SECURITY.md`](SECURITY.md) before your first commit; the names scanner it
describes does nothing until you fill it in.

The recipes here at the start are written-for-the-repository examples, kept so
the format has something to demonstrate and the checks have something to run
against. Delete them as your own accumulate.

## The format

One recipe per `.cook` file. YAML front matter, then steps.

```cook
---
title: Weeknight chickpea stew
servings: 4
tags: [vegetarian, one-pot, weeknight]
source: Invented for this repository
---

Heat the @olive oil{2%tbsp} in a #large pot{} over medium heat.

Add the @yellow onion{1}, diced, and cook ~{8%minutes} until soft.
```

- `@ingredient{quantity%unit}` — braces are required for a multi-word name.
  `@salt{}` means "some", with no quantity.
- `#cookware{}` — the same rule about braces.
- `~{10%minutes}` — a timer. It always takes braces.
- `--` starts a comment to the end of the line.

Front matter takes `title` and `source` (both required), and optionally
`servings`, `tags`, `cuisine`, `notes`, `course`, `time`, `yield`, `nutrition`,
and `author`. Tags come from the vocabulary in
[`tools/tags.txt`](tools/tags.txt). There is **no id
field**: a recipe is identified by its path, and Kitchen ERP follows renames
through git history rather than by writing anything into the file. Nothing in
this repository is ever written to by the application.

`source` is required for a licensing reason, not a tidy one — see
[`CONTRIBUTING.md`](CONTRIBUTING.md).

## Layout

```text
recipes/
  baking/         breads/ cakes/ cookies/ pies-and-tarts/
  basics/         eggs, dressings, stocks, doughs: what other recipes use
  breakfast/
  cocktails/
  desserts/       not baked: tiramisu, puddings, ice cream
  mains/          meat/ pasta/ pizza/ poultry/ sandwiches/ seafood/ thai/ vegetarian/
  sauces/
  sides/
  soups/          soups, stews and chilis
private/          gitignored: recipes you keep to yourself
tools/            the checks, and tests/ for them
.claude/skills/   how Claude Code adds and edits recipes here
```

The folder is the course, then the kind of dish; cuisine, diet, method and
occasion go in `tags`. Kitchen ERP's recipe list searches by title and path, so
the folders are how you find things there too. A recipe made of parts, like a
sourdough starter and its loaf, can be a folder of `.cook` files.

The directories are for humans. Kitchen ERP scans for `*.cook` anywhere under the
root, so you can reorganise freely; it follows the move through git history and
keeps each recipe's resolved ingredients attached.

## Checks

```bash
make setup     # install the git hooks
make check     # everything CI runs
```

- `make check-recipes` parses every file, validates the front matter, and fails
  on a malformed quantity or an unbalanced brace. A recipe that does not parse
  does not cost anything in Kitchen ERP, so it is worth catching here.
- `make check-images` checks recipe photos: your own, named after their
  recipe, small, and with no EXIF, XMP or IPTC block. `make strip-images`
  removes those blocks.
- `make check-personal` scans for the things a recipe collection leaks: email
  addresses, phone numbers, street addresses, coordinates, links into private
  storage, and a local denylist of names.
- `make check-markdown` keeps the documentation honest: heading levels, list
  markers, fenced blocks carrying a language, an 80-column line, and every
  relative link resolving to a file that exists. A renamed file otherwise
  leaves a dead link that GitHub renders as ordinary blue text.

The repository's own tools need Python 3 and git, nothing else. The Markdown
linter is the one thing from outside, and pre-commit installs it into its own
environment rather than yours.

## Adding a recipe

Ask Claude Code in this repository: name a dish, paste a link, or point it at a
clipped file. The [`add-recipes`](.claude/skills/add-recipes/SKILL.md) skill
writes the recipe in this repository's own words, checks it and opens a pull
request. `tools/fetch_source.py` reads the page, once, and says what it is.

For a page that needs you signed in, or that refuses automated reading, use the
clipper below. Don't put a page's own text in `private/`: Kitchen ERP indexes
that folder.

`make compare RECIPE=… SOURCE=…` checks a rewrite against its source. It fails
on eight or more words in a row from the source, and on any amount, time or
temperature that differs without a `-- changed:` line saying so.

## Clipping a recipe

```bash
make clipper-up   # then open http://127.0.0.1:9081
```

Drag **Clip recipe** to your bookmarks bar and click it on a recipe's page, or
give a link, or paste the text. Claude writes a draft in new words, and the page
shows it beside the original with what the checks found: copied wording, amounts
that differ, a recipe you may already have, and new ingredient names. Edit it,
then accept or discard it.

Accepting commits the recipe on a branch in `../cooklang-recipes-clipped/`, never
in this checkout. Send everything you have accepted to GitHub with:

```bash
make recipes-pr
```

Clips wait in `../cooklang-recipes-inbox/clips/`, which is never committed, and
carry on after a restart. The recipe's text goes to Claude under your own
`claude` login, with every tool off; nothing else leaves this computer. Another
model can be named with `RECIPES_CLAUDE_MODEL`, and another port with
`CLIPPER_PORT`. A page behind a paywall works only when you can see its steps.

## Editing

Ask Claude Code for a change in plain words, or edit in a browser or on a phone
with [CookCLI](https://github.com/cooklang/cookcli)'s own server:

```bash
make editor-user NAME=you   # once: asks for a password
make editor-up              # then open port 9080 on this computer's address
```

Anyone on your network can read the recipes, and only people you add can change
them. It uses plain HTTP, so keep it on a network you trust.

An edit is written straight to the file, and Kitchen ERP picks it up at its next
scan. It isn't committed: ask Claude Code to "save my recipe edits" when you are
done.

## Using it with Kitchen ERP

Point `RECIPES_PATH` at a checkout. It is mounted read-only; the application
indexes it and never writes to it.

```bash
# in kitchen-erp/.env
RECIPES_PATH=../cooklang-recipes
```

## Licence

MIT — see [`LICENSE`](LICENSE). That covers the recipe text in this repository,
which is all original. It does not and cannot license anything you add from
somewhere else; see [`CONTRIBUTING.md`](CONTRIBUTING.md) before adding a recipe
from a book or a website.
