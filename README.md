# gdrive-sync

Interactive, globally-installable CLI that syncs a Google Drive folder to a local directory. Pulls Google Docs/Sheets down as Markdown/CSV, and can push new local `.md` files up to Drive (one-time handoff). Works with both **My Drive** and **shared drives**. Optional per-folder processing can externalize images, capture comments, and emit an [Open Knowledge Format (OKF)](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md) bundle.

## What's inside
- Interactive menus (`gdrive-sync`) for init/sync/status.
- Non-interactive flags: `--pull`, `--push`, `--sync`, `--force`, `init --folder-id`, `status`.
- Folder picker that browses from the drive root (drill down, go back up, or jump via name search), across My Drive and shared drives.
- Global config at `~/.config/gdrive-sync/` (credentials + token).
- Local metadata at `.gdrive-sync/metadata.json` (drive folder id/name/path, shared `drive_id`, and per-folder `sync_options`).
- **Per-folder document processing options**, chosen at `init` (default: plain export — every enhancement is opt-in):
  - externalize embedded images to sibling files,
  - capture document comments as a `## Comments` section,
  - emit OKF metadata (per-document front matter + a generated `index.md`).
- Push support: scans for untracked `.md`, converts to HTML → Google Docs, mirrors folder structure, then tracks like remote files.

## Requirements
- Python 3.13+ (project uses src layout)
- `uv` package manager
- Google Cloud project with Drive API + Sheets API enabled
- OAuth client credentials JSON (Desktop app)

## Install
```bash
uv tool install .
# creates ~/.local/bin/gdrive-sync (ensure it's on PATH)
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
The wizard asks where the folder lives — **My Drive** or one of your **shared drives** — lets you browse from the drive root (drill in, **⬆ Go up one level**, **🔍 Search by name**, or **Use this folder (.)**), and then asks **how documents should be processed** (the three options below; all off by default). It downloads all supported files and writes `.gdrive-sync/metadata.json`.

Non-interactive (no prompts):
```bash
gdrive-sync init --folder-id=<drive_folder_id> [--images] [--comments] [--okf]
```
Each option defaults to off; pass `--images` / `--comments` / `--okf` (or the `--no-…` form) to set it. Works for shared-drive folders too; the owning shared drive is detected automatically.

## Document processing options
Three optional treatments are configured **per synced folder** and stored in `.gdrive-sync/metadata.json` under `sync_options`:

```json
"sync_options": { "externalize_images": false, "include_comments": false, "okf_metadata": false }
```

| Option | Off (default) | On |
|---|---|---|
| `externalize_images` | images stay inline as base64 in the `.md` | each image is written to a sibling file and linked |
| `include_comments` | comments are not fetched | a `## Comments` section is appended |
| `okf_metadata` | plain Markdown | OKF front matter per Doc + a generated root `index.md` |

- **Default for newly initialized folders is plain (all off).** Each is opt-in via the `init` prompt or the `init` flags above.
- **Backward compatibility:** a folder synced *before* this option existed has no `sync_options` block and keeps its previous behavior (all on) on the next pull, so existing syncs don't silently change.
- **To change a folder's options later**, re-run `gdrive-sync init` in it (the picker/prompt run again and overwrite `sync_options`), or edit the `sync_options` block in `.gdrive-sync/metadata.json`.
- Turning an option off cleans up after itself on the next pull: externalized image files are removed (images go back inline), and `index.md` is deleted when `okf_metadata` is off.
- The one-off `gdrive-sync --pull-file` always does a plain export (it has no per-folder config).

## Shared drives
- Choose a shared drive during the interactive `init`, or pass a shared-drive folder id to `init --folder-id`.
- The owning shared drive id is stored in `.gdrive-sync/metadata.json` as `drive_id` and is used to scope all subsequent pull/push operations.
- Pull, push, status, move/delete detection, and folder creation all operate inside the shared drive — no separate flags required.
- Existing My-Drive syncs are unaffected: their `drive_id` is simply `null`.

## OKF bundle output (when `okf_metadata` is on)
With OKF enabled, the synced directory is produced as an [OKF v0.1](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md) bundle.

**Per-document front matter** on each exported Doc:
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

**Bundle index** — a root `index.md` (declaring `okf_version: "0.1"`) regenerated on every sync, enumerating documents as `* [Title](<path>) — description/date`. `index.md`/`log.md` are reserved OKF names and are never pushed or listed as untracked. Applies to Docs only — Sheets stay plain CSV. (Markdown viewers that don't special-case YAML front matter render the block as a thematic rule + text; that's cosmetic.)

## Images in exported Docs (when `externalize_images` is on)
Google embeds images as base64 `data:` URIs — bloating the `.md`, breaking some viewers, and costing many tokens for an LLM. With this on, each embedded image is written next to the `.md` and the reference rewritten to a relative path:

```
MyDoc.md
MyDoc.image-1.png      # each image keeps its original format
MyDoc.image-2.jpg
```

- Naming: `<doc-name>.image-<n>.<ext>`, numbered in order of appearance.
- Lifecycle: regenerated when a Doc changes; moved with the Doc on rename/move; sent to `deleted-remotely/` with the Doc on remote delete.
- Already-synced Docs only re-externalize the next time they change on Drive; use `gdrive-sync --pull --force` to apply it to everything immediately.

## Comments in exported Docs (when `include_comments` is on)
Comments live in a separate Drive resource, so the tool fetches them and appends a `## Comments` section to the bottom of the `.md` — each with the quoted text it's anchored to, author, date, replies (as a bullet list), and a `[resolved]` marker:

```markdown
...document body...

---

## Comments

### 1. Alice Reviewer — 2026-06-20 [resolved]
> "projected revenue for Q3"

Where did this number come from? Needs a source.

- **Bob Author** (2026-06-21): From the finance deck; added a footnote.
- **Alice Reviewer** (2026-06-21): Thanks.
```

- Uses the existing `drive.readonly` scope — no extra permission needed.
- **Caveat:** adding/resolving a comment often doesn't change the document's modified time, so a comment-only change won't trigger a normal `--pull`. Use `--force` (e.g. on a weekly schedule) to refresh comments on every file.
- Applies to Docs only (Sheets export to CSV).

## Everyday commands
- `gdrive-sync` : Interactive status + menu (sync/pull/push/view details).
- `gdrive-sync --pull` : Download remote changes only.
- `gdrive-sync --push` : Upload new local `.md` files only (one-time handoff).
- `gdrive-sync --sync` : Pull then push.
- `gdrive-sync --force` : Re-download **every** file regardless of its modified time, then save. Combine with `--pull` or `--sync` (`--force` on its own implies a pull). Use it to pick up changes that don't bump a document's modified time — most notably new/edited **comments**.
- `gdrive-sync status` : Show counts of remote new/changed/deleted and local untracked markdown.

### Scheduling example
A normal incremental pull is cheap; a forced pull re-downloads everything. A common split is frequent incremental pulls plus a weekly forced one (useful when comments are enabled):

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
- "command not found": ensure `~/.local/bin` is on your PATH or activate the venv.
- Auth issues: delete `~/.config/gdrive-sync/token.json` and rerun any command to re-auth.
- Re-point to another Drive folder, or change a folder's processing options: rerun `gdrive-sync init` in the target directory.
- Stale local copies / want a clean re-pull: `gdrive-sync --pull --force` re-downloads every tracked file in place.
- Shared-drive folder not found: make sure your account is a member of the shared drive. If a previously initialized folder predates shared-drive support, re-run `init` so the owning `drive_id` gets recorded.
- Images not showing in a viewer: the externalized files sit next to the `.md`; make sure your Markdown viewer resolves relative image paths (in QLMarkdown, enable "Inline local images").
- "Google Sheets API has not been used …" warning: enable the Sheets API on your Cloud project (the warning includes the activation URL). Without it, multi-tab spreadsheets only export their first tab. Single-tab sheets are unaffected.

## Verification checklist
1) `uv tool install .`
2) `gdrive-sync setup --credentials-file ./credentials.json`
3) In a new folder: `gdrive-sync` → init wizard completes (incl. the processing-options prompt) and downloads files.
4) With all options off (default), exported Docs are plain Markdown — no front matter, no `## Comments`, inline images, no `index.md`.
5) `gdrive-sync init --folder-id=<id> --images --comments --okf` enables all three; confirm front matter, externalized `*.image-1.*`, a `## Comments` section, and a root `index.md`.
6) Remote edits show up with `gdrive-sync --pull`; `gdrive-sync --push` uploads new local `.md` (but not `index.md`).
7) `gdrive-sync --pull --force` re-downloads everything (summary shows files as updated, not unchanged).
8) Re-run `init` and toggle an option off; confirm it cleans up (e.g. `index.md` removed when OKF turned off).

## Attribution

This project is a fork of [mrozanski/google-drive-sync](https://github.com/mrozanski/google-drive-sync),
licensed under the [GNU Affero General Public License v3.0](LICENSE). The original `LICENSE` file is
retained and continues to govern this fork.

**Modifications by Florian Lippisch (June 2026):**
- Shared-drive support (browse, search, and sync Google Shared Drives)
- Image externalization (embedded base64 images written to sibling files)
- Document comments appended as a `## Comments` section
- Open Knowledge Format (OKF v0.1) output — per-document front matter and a generated `index.md`
- `--force` flag to re-download all files regardless of modified-time
- Per-folder document processing options configured at `init`
- Root-based folder picker with navigation (up/down, search)
