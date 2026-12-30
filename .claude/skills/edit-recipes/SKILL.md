---
name: edit-recipes
description: >-
    Change existing recipes from a plain request, one file or many, and
    save edits made in the browser editor. Use for "halve the sugar in…",
    "rename this ingredient everywhere", "save my recipe edits" or "save
    my phone edits".
---

# Edit recipes

`CONTRIBUTING.md` applies. This edits the main checkout, which Kitchen ERP reads
live, so keep each change small and finished.

## A change someone asks for

1. Run `git status` first. Uncommitted recipe changes are someone's edits from
   the browser editor: never overwrite, stash or discard them. If one is in a
   file you need, show it and ask.
2. Find the recipe by its title, not a guess at the path. If two fit, ask.
3. Change only what was asked. If the change makes another line wrong (a new pan
   size, a halved amount named again in a step), point it out and include it.
4. If the recipe credits a source and an amount changes, add a line:
   `-- changed: 100 g sugar, not 200 g`.
5. Run `make check`, show the diff, and commit after a yes.

For a change across many files, show the count and three examples before making
it, and use a worktree and a pull request, as in `add-recipes`.

## "Save my recipe edits"

1. `git status --short recipes` and `git diff recipes`. Include new files and
   photos.
2. Run `make check`. A phone's photo fails until `make strip-images` removes where
   it was taken. Look at each photo before it is committed.
3. Point out what looks like a slip: a missing brace, an amount ten times bigger,
   a person's name.
4. Show the diff in plain words, a line a recipe, and wait for a yes.
5. Commit only those files, then `git pull --rebase` and push. If `main` refuses
   the push, open a pull request instead.
