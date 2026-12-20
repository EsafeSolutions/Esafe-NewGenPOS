# Repository Guidelines

## Project Structure & Module Organization

`esafepos/` is the Frappe app. Keep server-side business logic in `esafepos/api/`, pure promotion rules in `esafepos/promotions/`, DocType definitions in `esafepos/esafepos/doctype/`, and the `/pos` page shell in `esafepos/www/`.

`frontend/` is the Vue 3/Vite POS client: views live in `frontend/src/views/`, reusable UI in `frontend/src/components/`, state in `frontend/src/stores/`, and global styles in `frontend/src/styles.css`. `esafepos/public/pos/` is generated frontend output; rebuild it instead of editing it directly. User-facing documentation is in `docs/`.

## Build, Test, and Development Commands

- `cd frontend && npm ci` installs the locked frontend dependencies.
- `cd frontend && npm run dev` starts Vite on port 8080 and proxies API requests to a local bench on port 8000.
- `cd frontend && npm run build` rebuilds the committed production bundle in `esafepos/public/pos/`.
- `python -m unittest esafepos.promotions.test_engine` runs the standalone promotion-engine suite from the repository root.
- `python scripts/test_shift_schedule.py` validates scheduling edge cases.
- `cd frontend && node parity-check.mjs` verifies the browser promotion mirror matches Python rules. Run `node barcode-check.mjs` and `node clock-check.mjs` when changing those utilities.

## Coding Style & Naming Conventions

Use four spaces for Python and two spaces for Vue/JavaScript/CSS. Python modules and functions use `snake_case`; Vue components use `PascalCase` filenames (for example, `PaymentOverlay.vue`); composables and stores use clear `camelCase` exports. Keep API endpoints narrowly scoped and preserve the `esafepos.api.*` namespace. Support Python 3.7 syntax compatibility.

Keep promotion behavior synchronized: update `esafepos/promotions/engine.py`, `frontend/src/promotions.js`, and relevant parity scenarios together. Use existing CSS variables and component patterns instead of introducing one-off colors or controls.

## Testing Guidelines

Add focused `unittest` cases named `test_<behavior>` beside the affected Python feature. Cover boundary conditions—dates, currencies, quantities, permissions, and offline behavior—when they change. For visual Vue changes, build the bundle and attach desktop/mobile screenshots to the PR.

## Commit & Pull Request Guidelines

Recent commits use concise imperative summaries, often version-prefixed (for example, `0.69.0: stock count from the till`) or scoped documentation prefixes such as `docs(website-guide): ...`. Keep commits focused.

PRs should state the user impact, list verification commands, link the issue when applicable, and include screenshots for UI changes. Commit regenerated `esafepos/public/pos/` assets with source changes under `frontend/src/`.

## Project Logbook Updates

For every project change or upgrade, update `docs/project-logbook-and-component-details.md` in the same change. Record the user-visible behavior and technical impact, the affected modules/components and data model where relevant, and the verification performed. For work not tied to a released version, add it under an `Unreleased` logbook heading; when a version is assigned, move or summarize the entry under that release. Keep the feature inventory, architecture, component responsibilities, and DocType overview current when the change affects them. Do not wait for the user to request this documentation update.

## Mandatory Version and Updated Stuffs Policy

For every completed project change, automatically increment the version without asking the user or waiting for a reminder. Use the next patch version by default; use a minor or major version when explicitly requested or warranted by compatibility. One coherent change set receives one version; intermediate edits and generated assets belong to that version. Synchronize `esafepos/__init__.py`, `frontend/package.json`, `frontend/package-lock.json` (including its root package), and `esafepos/release_notes.json`. Add the newest numbered release with unique typed change IDs, user-visible descriptions and any material limitations so the change appears in Updated Stuffs (Updates & versions). Update the project logbook and applicable user-guide release notes in the same change, rebuild production assets, and verify version alignment. Mention the new version and changes in the completion response. This applies to fixes, features, styling, configuration and documentation changes.
