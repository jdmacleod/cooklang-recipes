.DEFAULT_GOAL := help
PY ?= python3

help:  ## Show this help
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-18s %s\n", $$1, $$2}'

setup:  ## Install the git hooks and create private/
	pre-commit install
	@mkdir -p private
	@echo
	@echo "private/ is gitignored and is where real recipes go."
	@echo "Next: cp tools/denylist.example.txt tools/denylist.txt, add names, make denylist."

check-recipes:  ## Parse every recipe and validate its front matter
	$(PY) -m tools.check_recipes

check-images:  ## Check recipe photos: no metadata, small, beside their recipe
	$(PY) -m tools.check_images

strip-images:  ## Remove EXIF, XMP, IPTC and comments from every recipe photo
	$(PY) -m tools.check_images --strip

check-personal:  ## Scan for names, contacts, addresses, and private links
	$(PY) -m tools.scan_personal

check-markdown:  ## Lint the documentation for style and dead relative links
	$(PY) -m tools.check_links
	@command -v pymarkdown >/dev/null 2>&1 \
	  && pymarkdown --config .pymarkdown scan $$(git ls-files '*.md' | grep -v '^\.github/') \
	  || echo "  (pymarkdown not on PATH; pre-commit and CI run it. pipx install pymarkdownlnt)"

check-denylist:  ## Verify the committed digests and the salt agree
	$(PY) -m tools.denylist --self-test

denylist:  ## Regenerate tools/denylist.hashes from tools/denylist.txt
	$(PY) -m tools.denylist --write

compare:  ## Compare a rewrite with its source: make compare RECIPE=… SOURCE=…
	$(PY) -m tools.compare_source "$(RECIPE)" "$(SOURCE)"

test:  ## Test the tools
	$(PY) -m unittest -q

clipper-up:  ## Clip and review recipes in the browser on port 9081
	$(PY) -m tools.clipper.server

recipes-pr:  ## Open one pull request for the recipes accepted in the clipper
	$(PY) -m tools.clipper.accept

EDITOR_CONFIG ?= $(HOME)/.config/cooklang-recipes
export EDITOR_CONFIG

editor-user:  ## Add someone who may edit in the browser: make editor-user NAME=you
	@test -n "$(NAME)" || { echo "usage: make editor-user NAME=you"; exit 1; }
	@mkdir -p "$(EDITOR_CONFIG)" && chmod 700 "$(EDITOR_CONFIG)"
	docker compose run --rm editor cook server user add "$(NAME)" --role editor

editor-up:  ## Start the browser editor on port 9080
	docker compose up -d editor

editor-down:  ## Stop the browser editor
	docker compose down

check:  ## Everything CI runs
	$(PY) -m unittest -q
	$(PY) -m tools.denylist --self-test
	$(PY) -m tools.check_recipes
	$(PY) -m tools.check_images
	$(PY) -m tools.check_links
	$(PY) -m tools.scan_personal
	pre-commit run --all-files
