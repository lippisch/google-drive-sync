# gdrive-sync

Interactive, globally-installable CLI that syncs a Google Drive folder to a local directory. Pulls Google Docs/Sheets down as Markdown/CSV, and can push new local `.md` files up to Drive (one-time handoff). Works with both **My Drive** and **shared drives**. The synced directory is an [Open Knowledge Format (OKF)](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md) bundle.

## What's inside
- Interactive menus (`gdrive-sync`) for init/sync/status.
- Non-interactive flags: `--pull`, `--push`, `--sync`, `--force`, `init --folder-id`, `status`.
- Folder picker that browses from the drive root (drill down, go back up, or jump via name search), across My Drive and shared drives.
- Global config at `~/.config/gdrive-sync/` (credentials + token).
- Local metadata at `.gdrive-sync/metadata.json` (schema v3.0 with drive folder id/name/path and the shared `drive_id`).
- OKF bundle output: each exported Doc carries OKF YAML front matter, and a bundle-root `index.md` enumerating all documents is regenerated on every sync.
- Embedded images in exported Docs are externalized to sibling image files (no inline base64).
- Document comments are appended to the exported Markdown as a `## Comments` section.
- Push support: scans for untracked `.md`, converts to HTML → Google Docs, mirrors folder structure, then tracks like remote files.

## Requirements
- Python 3.13+ (project uses src layout)
- `uv` package manager
- Google Cloud project with Drive API + Sheets API enabled
- OAuth client credentials JSON (Desktop app)

## Install
```bash
uv tool install .
# creates ~/.local/bin/gdrive-sync (ensure it’s on PATH)
```
If you prefer a venv:
```bash
uv venv
source .venv/bin/activate
uv pip install -e .
```

## Update

```bash
# Check current installation
uv tool list

# Reinstall with the latest code
uv tool install --force .
```

## First-time setup (credentials)
1) In Google Cloud Console create OAuth client (Desktop) and download the JSON.  
2) Run:
```bash
gdrive-sync setup --credentials-file ./credentials.json
```
This copies the credentials to `~/.config/gdrive-sync/credentials.json` and clears any cached token. The first authenticated command will open a browser to grant scopes:
- `drive.readonly`
- `drive.file`
- `spreadsheets.readonly`

These scopes cover shared drives and document comments too, so no extra consent is needed for them. (Multi-tab spreadsheets additionally require the **Google Sheets API** to be enabled on your Cloud project — see Troubleshooting.)

## Initialize a folder
From the directory you want to sync:
```bash
gdrive-sync          # interactive init wizard
```
The wizard first asks where the folder lives — **My Drive** or one of your **shared drives** — then drops you at that drive's root to browse:
- Open a subfolder to drill in, or **⬆ Go up one level** to back out.
- **🔍 Search by name** to jump straight to a matching folder.
- **Use this folder (.)** to select the current folder (selecting the root syncs the whole drive).

Once confirmed, the tool downloads all supported files and creates `.gdrive-sync/metadata.json`.

Non-interactive:
```bash
gdrive-sync init --folder-id=<drive_folder_id>
```
This works for folders in a shared drive as well; the tool detects the owning shared drive automatically and records it in the metadata.

## Shared drives
- Choose a shared drive during the interactive `init`, or pass a shared-drive folder id to `init --folder-id`.
- The owning shared drive id is stored in `.gdrive-sync/metadata.json` as `drive_id` and is used to scope all subsequent pull/push operations.
- Pull, push, status, move/delete detection, and folder creation all operate inside the shared drive — no separate flags required.
- Existing My-Drive syncs are unaffected: their `drive_id` is simply `null`.

## OKF bundle output
The synced directory is produced as an [Open Knowledge Format (OKF) v0.1](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md) bundle so a reader — or an LLM — can tell what's available, how current each document is, and where it came from.

### Per-document front matter
Each exported Doc starts with a YAML front-matter block:

```yaml
---
type: Google Doc
title: "Quarterly Plan"
description: "FY24 planning doc"          # only when the Drive file has a description
resource: https://docs.google.com/document/d/<id>/edit
timestamp: 2022-01-10T12:34:56.000Z       # OKF: last meaningful change (Drive modifiedTime)
created: 2021-05-03T09:00:00.000Z         # producer-defined
exported: 2026-06-23T14:05:00Z            # producer-defined: when this snapshot was pulled
---
```

- `type` is the only OKF-required field; `title`/`description`/`resource`/`timestamp` are the recommended ones. `created` and `exported` are producer-defined extras (OKF consumers must ignore unknown keys). The `exported` stamp gives an LLM a reliable "as of" reference for judging age.
- Applies to Docs only — **Sheets stay plain CSV** (front matter would corrupt a CSV, and OKF concept files are Markdown).

### Bundle index (`index.md`)
A bundle-root `index.md` is regenerated on every `init`/`--pull`/`--sync`. It declares the OKF version and enumerates every synced document for progressive disclosure:

```markdown
---
okf_version: "0.1"
---

# My Drive > Quarterly Planning

<!-- Generated by gdrive-sync on 2026-06-23T14:05:00Z. -->

## /

* [Quarterly Plan](<Quarterly Plan.md>) — FY24 planning doc (modified 2022-01-10)
* [Budget](<Budget.csv>) — modified 2023-08-02

## appendix

* [Notes](<appendix/Notes.md>) — modified 2024-01-09
```

- `index.md` and `log.md` are **reserved** OKF filenames: the tool never uploads them on `--push` and never lists them as untracked in `status`.
- Conformance: every non-reserved `.md` (your exported Docs) carries a `type`, so the directory is a valid OKF bundle. CSV/image files are bundle assets, not OKF concepts.
- Note: Markdown viewers that don't special-case YAML front matter (including QLMarkdown) render the front-matter block as a thematic rule + text. That's cosmetic; the data is there for tooling.

## Images in exported Docs
Google exports Docs with images embedded as base64 `data:` URIs inside the Markdown. That bloats the `.md`, fails to render in some viewers, and is very token-expensive to feed to an LLM. On pull, the tool extracts each embedded image to its own file next to the `.md` and rewrites the references to relative paths:

```
MyDoc.md
MyDoc.image-1.png      # each image keeps its original format
MyDoc.image-2.jpg
```

- Naming: `<doc-name>.image-<n>.<ext>`, numbered in order of appearance; the extension reflects the image's real format (PNG stays PNG, JPEG stays JPEG, …).
- Lifecycle: when a Doc changes, its image files are regenerated (stale ones removed); when a Doc is renamed/moved, its images move with it; when a Doc is deleted remotely, its images go to `deleted-remotely/` alongside the `.md`.
- This also applies to the one-off `gdrive-sync --pull-file` download.
- Already-synced Docs only re-externalize the next time they change on Drive; use `gdrive-sync --pull --force` to apply it to everything immediately.

## Comments in exported Docs
Comments aren't part of the Doc export — they live in a separate Drive resource — so the tool fetches them and appends a `## Comments` section to the bottom of the exported `.md`. Each comment shows the text it was anchored to, the author, the date, the body, threaded replies, and a `[resolved]` marker when applicable:

```markdown
...document body...

---

## Comments

### 1. Alice Reviewer — 2026-06-20
> "projected revenue for Q3"

Where did this number come from? Needs a source.

  ↳ Bob Author (2026-06-21): From the finance deck; added a footnote.
  ↳ Alice Reviewer (2026-06-21): Thanks. [resolved]
```

- Uses the existing `drive.readonly` scope — no extra permission needed.
- Refreshed whenever the Doc's content is re-pulled. **Caveat:** adding or resolving a comment often does not change the document's modified time, so a comment-only change won't trigger a normal `--pull`. Use `--force` (e.g. on a weekly schedule) to refresh comments on every file.
- Applies to Docs only (Sheets export to CSV).

## Everyday commands
- `gdrive-sync` : Interactive status + menu (sync/pull/push/view details).
- `gdrive-sync --pull` : Download remote changes only.
- `gdrive-sync --push` : Upload new local `.md` files only (one-time handoff).
- `gdrive-sync --sync` : Pull then push.
- `gdrive-sync --force` : Re-download **every** file regardless of its modified time, then save. Combine with `--pull` or `--sync` (`--force` on its own implies a pull). Use it to pick up changes that don't bump a document's modified time — most notably new/edited **comments**.
- `gdrive-sync status` : Show counts of remote new/changed/deleted and local untracked markdown.

### Scheduling example
A normal incremental pull is cheap; a forced pull re-downloads everything. A common split is frequent incremental pulls plus a weekly forced one to refresh comments:

```cron
# incremental pull every 30 min
*/30 * * * *  cd /path/to/synced/dir && gdrive-sync --pull

# full refresh (comments, etc.) Sundays at 03:17
17 3 * * 0    cd /path/to/synced/dir && gdrive-sync --pull --force
```

## Push behavior (one-way handoff)
- Any untracked `.md` under the synced root is uploaded as a Google Doc, preserving relative folders by creating missing Drive folders.
- Generated/derived files are never pushed: the `.gdrive-sync/` and `deleted-remotely/` directories and the reserved `index.md` / `log.md` files are skipped.
- After upload, the file is tracked with its Drive ID like any remote file.
- Drive remains source of truth: later pulls overwrite local edits to uploaded files.

## Paths & config
- Global: `~/.config/gdrive-sync/{credentials.json, token.json, config.json}`
- Local (per repo): `.gdrive-sync/metadata.json`

## Troubleshooting
- “command not found”: ensure `~/.local/bin` is on your PATH or activate the venv.
- Auth issues: delete `~/.config/gdrive-sync/token.json` and rerun any command to re-auth.
- Re-point to another Drive folder: rerun `gdrive-sync init --folder-id=...` in the target directory (will refresh metadata and pull).
- Stale local copies / want a clean re-pull: `gdrive-sync --pull --force` re-downloads every tracked file in place.
- Shared-drive folder not found: make sure your account is a member of the shared drive. If a previously initialized folder predates shared-drive support, re-run `init` so the owning `drive_id` gets recorded.
- Images not showing in a viewer: the externalized files sit next to the `.md`; make sure your Markdown viewer resolves relative image paths (in QLMarkdown, enable "Inline local images").
- “Google Sheets API has not been used …” warning: enable the Sheets API on your Cloud project (the warning includes the activation URL). Without it, multi-tab spreadsheets only export their first tab. Single-tab sheets are unaffected.

## Verification checklist
1) `uv tool install .`
2) `gdrive-sync setup --credentials-file ./credentials.json`
3) In a new folder: `gdrive-sync` → init wizard completes and downloads files.
4) Remote edits show up with `gdrive-sync --pull`.
5) New local `.md` uploads with `gdrive-sync --push`.
6) `gdrive-sync` shows interactive status/menu in an initialized folder.
7) Init against a shared drive (or a folder inside one) and confirm pull/push work.
8) Pull a Doc containing an image and confirm `*.image-1.*` files appear next to the `.md` with the base64 removed.
9) Pull a Doc that has comments and confirm a `## Comments` section is appended.
10) `gdrive-sync --pull --force` re-downloads everything (summary shows files as updated, not unchanged).
11) Open an exported `.md` and confirm the OKF front matter (`type`, `timestamp`, `created`, `exported`) is at the top.
12) Confirm a root `index.md` exists (with `okf_version: "0.1"` and a bullet list of documents) and that `--push` does not try to upload it.
