"""Sync manager for incremental synchronization."""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Set

from gdrive_sync.comments import format_comments
from gdrive_sync.drive_client import DriveClient
from gdrive_sync.images import clear_doc_images, doc_image_paths, externalize_images
from gdrive_sync.metadata import Metadata
from gdrive_sync.okf import build_index, format_frontmatter
from gdrive_sync.utils import sanitize_filename


class SyncError(Exception):
    """Raised when sync operations fail."""


def _now_iso() -> str:
    return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


class SyncManager:
    """Manages incremental synchronization between Drive and local directory."""

    def __init__(self, drive_client: DriveClient, target_dir: Path, metadata: Metadata,
                 force: bool = False):
        self.drive_client = drive_client
        self.target_dir = target_dir
        self.metadata = metadata
        self.drive_id = metadata.drive_id()
        # Per-folder document treatment (image externalization, comments, OKF).
        self.options = metadata.sync_options()
        # When force is set, re-download every file regardless of its modified time
        # (e.g. to pick up comments, which don't bump the document's modified time).
        self.force = force
        self.deleted_dir = target_dir / "deleted-remotely"
        self.stats = {
            "new": 0,
            "updated": 0,
            "moved": 0,
            "deleted": 0,
            "unchanged": 0,
            "errors": 0,
            "folders": 0,
        }

    def sync_folder(self, folder_id: str, current_path: Path | None = None,
                    drive_file_ids: Set[str] | None = None) -> None:
        if current_path is None:
            current_path = self.target_dir
        if drive_file_ids is None:
            drive_file_ids = set()

        print(f"\n📁 Syncing folder: {current_path.relative_to(self.target_dir) if current_path != self.target_dir else '.'}")
        try:
            files = self.drive_client.list_files(folder_id, drive_id=self.drive_id)
            for file in files:
                file_name = sanitize_filename(file["name"])
                file_id = file["id"]
                mime_type = file["mimeType"]
                modified_time = file["modifiedTime"]
                drive_file_ids.add(file_id)

                if self.drive_client.is_folder(mime_type):
                    subfolder_path = current_path / file_name
                    subfolder_path.mkdir(parents=True, exist_ok=True)
                    self.stats["folders"] += 1
                    self.sync_folder(file_id, subfolder_path, drive_file_ids)
                elif self.drive_client.is_supported_file(mime_type):
                    needs_sync = self.force or self.metadata.is_file_changed(file_id, modified_time)
                    has_moved = self._check_if_file_moved(file_id, file_name, current_path)

                    if needs_sync:
                        self._sync_file(file, current_path)
                    elif has_moved:
                        self._move_file(file, current_path)
                    else:
                        print(f"  ⏭️  Unchanged: {file_name}")
                        self.stats["unchanged"] += 1
                else:
                    print(f"  ⏭️  Skipping unsupported file: {file_name} ({mime_type})")
                    self.stats["unchanged"] += 1
        except Exception as exc:
            self.stats["errors"] += 1
            raise SyncError(f"Failed to sync folder {folder_id}: {exc}")

    def handle_deletions(self, drive_file_ids: Set[str]) -> None:
        deleted_files = self.metadata.get_deleted_files(drive_file_ids)
        if not deleted_files:
            return

        print(f"\n🗑️  Processing {len(deleted_files)} deleted file(s)...")
        self.deleted_dir.mkdir(parents=True, exist_ok=True)

        for file_id, meta in deleted_files.items():
            try:
                self._move_to_deleted(file_id, meta)
            except Exception as exc:
                print(f"  ✗ Error moving deleted file: {exc}")
                self.stats["errors"] += 1

    def write_index(self) -> None:
        """Write (or, when OKF is disabled, remove) the OKF bundle-root index.md."""
        index_path = self.target_dir / "index.md"
        if not self.options.get("okf_metadata"):
            # Don't leave a stale index behind if OKF output was turned off.
            if index_path.exists():
                try:
                    index_path.unlink()
                except OSError:
                    pass
            return
        content = build_index(
            self.metadata.get_all_files(),
            bundle_title=self.metadata.drive_folder_display(),
            generated=_now_iso(),
        )
        index_path.write_text(content, encoding="utf-8")

    def _check_if_file_moved(self, file_id: str, file_name: str, current_path: Path) -> bool:
        file_meta = self.metadata.get_file(file_id)
        if not file_meta:
            return False

        file_type = file_meta.get("type")
        if file_type == "doc":
            expected_rel = str((current_path / f"{file_name}.md").relative_to(self.target_dir))
        elif file_type == "sheet":
            expected_rel = str((current_path / f"{file_name}.csv").relative_to(self.target_dir))
        else:
            expected_rel = str((current_path / file_name).relative_to(self.target_dir))

        return file_meta.get("path") != expected_rel

    def _move_file(self, file: Dict[str, Any], new_path: Path) -> None:
        file_id = file["id"]
        file_name = sanitize_filename(file["name"])
        modified_time = file["modifiedTime"]
        file_meta = self.metadata.get_file(file_id)
        if not file_meta:
            return

        try:
            old_rel_path = file_meta["path"]
            old_full_path = self.target_dir / old_rel_path
            file_type = file_meta.get("type")
            if file_type == "doc":
                new_file_name = f"{file_name}.md"
            elif file_type == "sheet":
                new_file_name = f"{file_name}.csv"
            else:
                new_file_name = file_name

            new_full_path = new_path / new_file_name
            new_rel_path = str(new_full_path.relative_to(self.target_dir))

            if old_full_path.exists():
                new_full_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(old_full_path), str(new_full_path))
                print(f"  📦 Moved: {file_name}")
                print(f"     From: {old_rel_path}")
                print(f"     To: {new_rel_path}")

                if file_type == "sheet":
                    old_dir = old_full_path.parent
                    old_base = old_full_path.stem
                    for related_file in old_dir.glob(f"{old_base}-*.csv"):
                        sheet_suffix = related_file.name[len(old_base):]
                        new_related = new_full_path.parent / f"{new_full_path.stem}{sheet_suffix}"
                        shutil.move(str(related_file), str(new_related))
                        print(f"     Also moved: {related_file.name} → {new_related.name}")

                if file_type == "doc":
                    old_dir = old_full_path.parent
                    old_base = old_full_path.stem
                    for image_file in doc_image_paths(old_dir, old_base):
                        image_suffix = image_file.name[len(old_base):]
                        new_image = new_full_path.parent / f"{new_full_path.stem}{image_suffix}"
                        shutil.move(str(image_file), str(new_image))
                        print(f"     Also moved: {image_file.name} → {new_image.name}")

                self.metadata.add_file(file_id, new_rel_path, modified_time, file_type,
                                       title=file.get("name"), description=file.get("description"))
                self.stats["moved"] += 1
            else:
                print(f"  ⚠️  File moved but not found locally, re-syncing: {file_name}")
                self._sync_file(file, new_path)
        except Exception as exc:
            print(f"  ✗ Error moving {file_name}: {exc}")
            self.stats["errors"] += 1

    def _sync_file(self, file: Dict[str, Any], current_path: Path) -> None:
        file_id = file["id"]
        # The on-disk name is always the sanitized form; the raw name (file["name"])
        # is only used for display and the OKF `title`. Keeping these consistent with
        # _check_if_file_moved / _move_file avoids spurious "moved" reports for docs
        # whose titles contain characters like : / * ? " < > |.
        safe_name = sanitize_filename(file["name"])
        mime_type = file["mimeType"]
        modified_time = file["modifiedTime"]
        is_new = self.metadata.get_file(file_id) is None

        try:
            if self.drive_client.is_google_doc(mime_type):
                self._sync_google_doc(file, current_path)
                rel_path = str((current_path / f"{safe_name}.md").relative_to(self.target_dir))
                file_type = "doc"
            elif self.drive_client.is_google_sheet(mime_type):
                self._sync_google_sheet(file_id, safe_name, current_path)
                rel_path = str((current_path / f"{safe_name}.csv").relative_to(self.target_dir))
                file_type = "sheet"
            else:
                return

            self.metadata.add_file(file_id, rel_path, modified_time, file_type,
                                   title=file.get("name"), description=file.get("description"))
            if is_new:
                self.stats["new"] += 1
            else:
                self.stats["updated"] += 1
        except Exception as exc:
            print(f"  ✗ Error syncing {file['name']}: {exc}")
            self.stats["errors"] += 1

    def _sync_google_doc(self, file: Dict[str, Any], target_path: Path) -> None:
        file_id = file["id"]
        display_name = file["name"]
        file_name = sanitize_filename(display_name)  # on-disk stem
        print(f"  📄 Syncing Doc: {display_name}")
        content = self.drive_client.export_google_doc(file_id)
        markdown = content.decode("utf-8", errors="replace")

        # Always clear any previously externalized images (so turning the option
        # off cleans them up); only regenerate them when the option is on.
        clear_doc_images(target_path, file_name)
        if self.options.get("externalize_images"):
            markdown = externalize_images(markdown, target_path, file_name)

        if self.options.get("okf_metadata"):
            markdown = format_frontmatter(file, "doc", _now_iso()) + markdown
        if self.options.get("include_comments"):
            markdown += format_comments(self.drive_client.list_comments(file_id))

        output_file = target_path / f"{file_name}.md"
        output_file.write_text(markdown, encoding="utf-8")
        print(f"     ✓ Saved: {output_file.name}")

    def _sync_google_sheet(self, file_id: str, file_name: str, target_path: Path) -> None:
        print(f"  📊 Syncing Sheet: {file_name}")
        sheets = self.drive_client.get_sheet_tabs(file_id)
        if len(sheets) == 1:
            content = self.drive_client.export_google_sheet(file_id)
            output_file = target_path / f"{file_name}.csv"
            output_file.write_bytes(content)
            print(f"     ✓ Saved: {output_file.name}")
        else:
            print(f"     Found {len(sheets)} sheets, exporting individually...")
            for sheet in sheets:
                sheet_title = sanitize_filename(sheet["title"])
                sheet_id = sheet["sheetId"]
                try:
                    content = self.drive_client.export_sheet_tab(file_id, sheet_id)
                    output_file = target_path / f"{file_name}-{sheet_title}.csv"
                    output_file.write_bytes(content)
                    print(f"     ✓ Saved: {output_file.name}")
                except Exception as exc:
                    print(f"     ✗ Error exporting sheet '{sheet_title}': {exc}")

    def _move_to_deleted(self, file_id: str, meta: Dict[str, Any]) -> None:
        original_path = self.target_dir / meta["path"]
        if not original_path.exists():
            self.metadata.remove_file(file_id)
            return

        target_path = self._get_unique_path(self.deleted_dir / original_path.name)
        shutil.move(str(original_path), str(target_path))
        print(f"  🗑️  Moved to deleted: {original_path.name} → {target_path.name}")

        # A deleted doc takes its externalized images with it.
        if meta.get("type") == "doc":
            for image_file in doc_image_paths(original_path.parent, original_path.stem):
                image_target = self._get_unique_path(self.deleted_dir / image_file.name)
                shutil.move(str(image_file), str(image_target))
                print(f"  🗑️  Moved to deleted: {image_file.name} → {image_target.name}")

        self.metadata.remove_file(file_id)
        self.stats["deleted"] += 1

    def _get_unique_path(self, path: Path) -> Path:
        if not path.exists():
            return path
        stem, suffix = path.stem, path.suffix
        counter = 2
        while True:
            candidate = path.parent / f"{stem} ({counter}){suffix}"
            if not candidate.exists():
                return candidate
            counter += 1

    def print_summary(self) -> None:
        print("\n" + "=" * 50)
        print("Sync Summary:")
        print("=" * 50)
        print(f"  ✨ New files:      {self.stats['new']}")
        print(f"  🔄 Updated files:  {self.stats['updated']}")
        print(f"  📦 Moved files:    {self.stats['moved']}")
        print(f"  🗑️  Deleted files:  {self.stats['deleted']}")
        print(f"  ⏭️  Unchanged:      {self.stats['unchanged']}")
        print(f"  📁 Folders:        {self.stats['folders']}")
        if self.stats["errors"] > 0:
            print(f"  ✗ Errors:         {self.stats['errors']}")
        print("=" * 50)
