from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime

import typer
from rich.console import Console

from gdrive_sync.auth import AuthenticationError, get_drive_service, get_sheets_service
from gdrive_sync.drive_client import DriveClient, DriveClientError
from gdrive_sync.folder_picker import pick_folder, pick_file
from gdrive_sync.global_config import GlobalConfig, GlobalConfigError
from gdrive_sync.interactive import (
    prompt_main_menu,
    prompt_uninitialized,
    prompt_overwrite_action,
    prompt_sync_options,
)
from gdrive_sync.local_config import LocalConfig, find_local_root
from gdrive_sync.metadata import Metadata, MetadataError
from gdrive_sync.status import collect_status
from gdrive_sync.sync_manager import SyncError, SyncManager
from gdrive_sync.uploader import UploadError, Uploader
from gdrive_sync.utils import sanitize_filename

app = typer.Typer(help="Google Drive interactive sync CLI")
console = Console()

# Defaults for a freshly initialized folder: plain export, every enhancement
# opt-in. (Folders synced before this feature keep their old all-on behavior —
# see metadata.sync_options.)
INIT_DEFAULT_OPTIONS: Dict[str, bool] = {
    "externalize_images": False,
    "include_comments": False,
    "okf_metadata": False,
}


def _build_drive_client(global_config: GlobalConfig) -> DriveClient:
    drive_service = get_drive_service(global_config)
    sheets_service = get_sheets_service(global_config)
    return DriveClient(drive_service, sheets_service)


def _perform_init(root: Path, drive_client: DriveClient, metadata: Metadata,
                  folder_id: Optional[str] = None, options: Optional[Dict[str, bool]] = None) -> None:
    if options is None:
        options = dict(INIT_DEFAULT_OPTIONS)
    if folder_id:
        folder_id, folder_name, folder_path, drive_id = _resolve_folder_info(drive_client, folder_id)
    else:
        folder_id, folder_name, folder_path, drive_id = pick_folder(drive_client)
    metadata.set_drive_folder(folder_id, folder_name, folder_path, drive_id)
    metadata.set_sync_options(options)
    sync_manager = SyncManager(drive_client, root, metadata)
    drive_ids = set()
    sync_manager.sync_folder(folder_id, drive_file_ids=drive_ids)
    sync_manager.handle_deletions(drive_ids)
    sync_manager.write_index()
    metadata.save()
    sync_manager.print_summary()
    console.print("\nFolder initialized and files downloaded.")


def _ensure_local_config() -> LocalConfig:
    local = find_local_root()
    if not local:
        raise typer.BadParameter(
            "No .gdrive-sync metadata found in current or parent directories. Run `gdrive-sync init`."
        )
    return local


def _resolve_folder_info(drive_client: DriveClient, folder_id: str):
    meta = drive_client.service.files().get(
        fileId=folder_id, fields="id,name,driveId", supportsAllDrives=True
    ).execute()
    path = drive_client.get_folder_path(folder_id)
    return meta["id"], meta["name"], path, meta.get("driveId")


def _run_pull(local: LocalConfig, drive_client: DriveClient, force: bool = False) -> None:
    metadata = local.load_metadata()
    sync_manager = SyncManager(drive_client, local.root, metadata, force=force)
    drive_ids = set()
    sync_manager.sync_folder(metadata.drive_folder_id(), drive_file_ids=drive_ids)
    sync_manager.handle_deletions(drive_ids)
    sync_manager.write_index()
    metadata.save()
    sync_manager.print_summary()


def _run_push(local: LocalConfig, drive_client: DriveClient) -> None:
    metadata = local.load_metadata()
    uploader = Uploader(drive_client, metadata, local.root)
    uploaded = uploader.upload_all()
    if uploaded:
        console.print(f"Uploaded {len(uploaded)} file(s).")
    else:
        console.print("No new markdown files to upload.")


def _run_sync(local: LocalConfig, drive_client: DriveClient, force: bool = False) -> None:
    _run_pull(local, drive_client, force=force)
    _run_push(local, drive_client)


def _write_file_with_prompt(path: Path, content: bytes) -> bool:
    if path.exists():
        action = prompt_overwrite_action(path.name)
        if action == "Quit":
            return False
        if action == "Keep both (append timestamp)":
            timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
            path = path.with_name(f"{path.stem}-{timestamp}{path.suffix}")
    path.write_bytes(content)
    console.print(f"Saved {path}")
    return True


def _run_pull_file(output_dir: Path, drive_client: DriveClient) -> None:
    # One-off grab of a single file: a plain export (no per-folder config applies
    # here). For image externalization / comments / OKF, init a synced folder.
    file = pick_file(drive_client)
    mime = file["mimeType"]
    name = sanitize_filename(file["name"])

    if drive_client.is_google_doc(mime):
        content = drive_client.export_google_doc(file["id"])
        target = output_dir / f"{name}.md"
        _write_file_with_prompt(target, content)
        return

    if drive_client.is_google_sheet(mime):
        sheets = drive_client.get_sheet_tabs(file["id"])
        if len(sheets) == 1:
            content = drive_client.export_google_sheet(file["id"])
            target = output_dir / f"{name}.csv"
            _write_file_with_prompt(target, content)
        else:
            for sheet in sheets:
                content = drive_client.export_sheet_tab(file["id"], sheet["sheetId"])
                sheet_title = sanitize_filename(sheet['title'])
                target = output_dir / f"{name}-{sheet_title}.csv"
                if not _write_file_with_prompt(target, content):
                    return
        return

    raise DriveClientError("Selected file is not a Google Doc or Sheet.")


@app.callback(invoke_without_command=True)
def entrypoint(
    ctx: typer.Context,
    pull: bool = typer.Option(False, "--pull", help="Download changes only"),
    push: bool = typer.Option(False, "--push", help="Upload local .md files only"),
    sync: bool = typer.Option(False, "--sync", help="Pull then push"),
    force: bool = typer.Option(False, "--force", help="With --pull/--sync, re-download every file (ignore the modified-time check; picks up comment-only changes)"),
    pull_file: bool = typer.Option(False, "--pull-file", help="One-off download of a single Drive Doc/Sheet"),
) -> None:
    if ctx.invoked_subcommand:
        return

    global_config = GlobalConfig()
    try:
        drive_client = _build_drive_client(global_config)
    except (AuthenticationError, GlobalConfigError) as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1)

    if pull_file:
        try:
            _run_pull_file(Path.cwd(), drive_client)
        except (DriveClientError, SyncError, UploadError, MetadataError) as exc:
            console.print(f"[red]{exc}[/red]")
            raise typer.Exit(code=1)
        return

    if pull or push or sync or force:
        local = _ensure_local_config()
        try:
            if sync:
                _run_sync(local, drive_client, force=force)
            elif pull:
                _run_pull(local, drive_client, force=force)
            elif push:
                _run_push(local, drive_client)
            else:  # --force on its own implies a forced pull
                _run_pull(local, drive_client, force=force)
        except (SyncError, UploadError, MetadataError, DriveClientError) as exc:
            console.print(f"[red]{exc}[/red]")
            raise typer.Exit(code=1)
        return

    # Interactive mode
    local = find_local_root()
    if not local:
        if prompt_uninitialized():
            metadata = Metadata(Path.cwd())
            options = prompt_sync_options(dict(INIT_DEFAULT_OPTIONS))
            try:
                _perform_init(Path.cwd(), drive_client, metadata, options=options)
            except (DriveClientError, SyncError, MetadataError) as exc:
                console.print(f"[red]{exc}[/red]")
                raise typer.Exit(code=1)
        return

    metadata = local.load_metadata()
    status = collect_status(drive_client, metadata, local.root)
    choice = prompt_main_menu(status)
    try:
        if choice == "Sync (pull + push)":
            _run_sync(local, drive_client)
        elif choice == "Pull only (download changes)":
            _run_pull(local, drive_client)
        elif choice == "Push only (upload local files)":
            _run_push(local, drive_client)
        elif choice == "View details":
            status.display()
    except (SyncError, UploadError, MetadataError, DriveClientError) as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1)


@app.command()
def setup(credentials_file: Optional[Path] = typer.Option(
    None,
    help="Path to OAuth client credentials JSON; defaults to ./credentials.json if present",
)) -> None:
    global_config = GlobalConfig()
    source = credentials_file or Path("credentials.json")
    if not source.exists():
        console.print("Provide the credentials file with --credentials-file (download from Google Cloud Console).")
        raise typer.Exit(code=1)
    try:
        global_config.install_credentials(source)
        global_config.clear_token()
        console.print(f"Credentials stored at {global_config.credentials_path}. Token cache cleared.")
    except GlobalConfigError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1)


@app.command()
def init(
    folder_id: Optional[str] = typer.Option(None, "--folder-id", help="Google Drive folder id for non-interactive init"),
    images: Optional[bool] = typer.Option(None, "--images/--no-images", help="Externalize embedded images to files (default: off)"),
    comments: Optional[bool] = typer.Option(None, "--comments/--no-comments", help="Append document comments (default: off)"),
    okf: Optional[bool] = typer.Option(None, "--okf/--no-okf", help="Emit OKF front matter + index.md (default: off)"),
    local_root: Optional[Path] = None,
) -> None:
    root = (local_root or Path.cwd()).resolve()
    global_config = GlobalConfig()
    drive_client = _build_drive_client(global_config)
    metadata = Metadata(root)

    overrides = {"externalize_images": images, "include_comments": comments, "okf_metadata": okf}
    base = dict(INIT_DEFAULT_OPTIONS)
    base.update({key: value for key, value in overrides.items() if value is not None})
    # Interactive (no folder id given): confirm via the checkbox, pre-seeded with
    # any flags passed. Non-interactive: use the flags/defaults as-is.
    options = prompt_sync_options(base) if folder_id is None else base

    try:
        _perform_init(root, drive_client, metadata, folder_id=folder_id, options=options)
    except (DriveClientError, SyncError, MetadataError) as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1)


@app.command()
def status() -> None:
    global_config = GlobalConfig()
    drive_client = _build_drive_client(global_config)
    local = _ensure_local_config()
    metadata = local.load_metadata()
    report = collect_status(drive_client, metadata, local.root)
    report.display()


if __name__ == "__main__":  # pragma: no cover
    app()
