# Stemlab

Power-user stem separation workbench. Python engine + CLI (`stemlab/`), FastAPI server (`stemlab/server/`), Electron+React UI (`app/`). The unreleased PyQt predecessor lives in `archive/v1/` and is dead; never import from it. The first release is 1.0; the `v2` branch name is the rewrite's, not the version's.

## Commands
- `uv sync --extra dev --extra server` — install
- `uv run stemlab bootstrap` — install torch for the detected GPU, the model libraries and onnxruntime. `uv sync` removes them again (they are not declared dependencies); rerun bootstrap after it, or use `uv sync --inexact`
- `uv run stemlab doctor` — show detected OS / GPU / torch flavor
- `uv run stemlab run recipes/<name>.yaml <audio>` — run a recipe
- `uv run stemlab serve` — API on :8787 for the UI
- `uv run pytest` — tests; `uv run ruff check .` — lint
- `uv run python scripts/check_comments.py` — the comment check; pytest and CI (`no-comments`) run it too
- `cd app && pnpm i && pnpm dev` — UI against a running server
- `cd app && pnpm build && pnpm desktop` — the Electron app; it starts the server itself (`app/src/main/`)
- `cd app && pnpm dist` — the installer; the installed app makes its own Python env with uv on first start

## Rules
- Backends implement `stemlab/backends/base.py`; never call a backend from the UI or server directly, always through the runner.
- All knobs are declared in the backend's `supported_params`; the UI form is generated from the recipe JSON Schema, never hand-built.
- Model weights never enter git. Registry root is `stemlab.paths.models_dir()`: `$STEMLAB_HOME/models/`, default `~/.stemlab/models/` (the test suite points `STEMLAB_HOME` at a temp dir).
- Torch is never a declared dependency of the package; the bootstrap installs the right flavor. Tests must pass on CPU.
- MSST is a pinned submodule at `third_party/msst`; wrap, don't modify.
- Every run writes `run.json` with resolved params and model sha256s. If a result can't be reproduced from `run.json`, that's a bug.
- A PR that touches `stemlab/`, `app/src/`, `app/scripts/`, `app/electron-builder.cjs`, `app/package.json`, `recipes/`, `third_party/` or `pyproject.toml` adds a changelog fragment, `changelog.d/<issue>.<type>.md` or `+<slug>.<type>.md`; CI (`changelog-check`) fails without one (README: Releases). Releases are cut by merging the bot's `release/next` PR; never bump versions or push `v*` tags by hand.
- No comments in `stemlab/`, `tests/` or `app/src/`. Only four kinds may stay: a license header, a tool directive that names its rule (`# noqa: F401`, `eslint-disable-next-line <rule>`), a docstring or `/** */` on a public API (public module-level or public-class member in Python, `export`ed in TS), and an `http(s)://` link to the outside constraint. `scripts/check_comments.py` enforces it. When code needs a comment to make sense, rename, extract, type or test it instead.
- Plan and decisions: see the handoff doc (link in README).

## Agent skills

Skills live in `.agents/skills/` and `.claude/skills/` (the same files twice, so Codex, Claude Code and Windows
checkouts all find them), installed from `mattpocock/skills`, `t3dotgg/tstack`, `cursor/plugins` (`unslop`),
`anthropics/skills` (`frontend-design`) and `pbakaus/impeccable`, and pinned by `skills-lock.json`. Don't edit them
here; update with `npx skills update -p -y`, then copy any folder it turned into a symlink back. A skill added to the
lock also needs its two lines in `.coderabbit.yaml`.

- Issue tracker: GitHub Issues on `mikeallisonJS/stemlab`, via the `gh` CLI. See `docs/agents/issue-tracker.md`.
- Triage labels: the five defaults (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`).
  `ready-for-agent` sets Phoebe to work. See `docs/agents/triage-labels.md`.
- Domain docs: single-context, `GLOSSARY.md` at the root and `docs/adr/`, each created once there is something to
  record. See `docs/agents/domain.md`.
