"""Interactive Drive folder picker."""
from __future__ import annotations

from typing import Optional, Tuple

import questionary
import typer

from gdrive_sync.drive_client import DriveClient, DriveClientError
from gdrive_sync.interactive import confirm_selection, prompt_folder_search, prompt_file_search

_MY_DRIVE = "__my_drive__"


def _pick_location(drive_client: DriveClient) -> Tuple[Optional[str], Optional[str]]:
    """Let the user choose My Drive or one of their shared drives.

    Returns (drive_id, drive_name); drive_id is None for My Drive.
    """
    try:
        shared = drive_client.list_shared_drives()
    except DriveClientError as exc:
        print(f"Could not list shared drives ({exc}); using My Drive.")
        shared = []

    if not shared:
        return None, None

    choices = [{"name": "My Drive", "value": _MY_DRIVE}]
    for drive in shared:
        choices.append({"name": f"Shared drive: {drive['name']}", "value": drive})
    choices.append("Exit")

    selection = questionary.select("Where is the folder you want to sync?", choices=choices).ask()
    if selection == "Exit" or selection is None:
        raise typer.Exit(code=0)
    if selection == _MY_DRIVE:
        return None, None
    return selection["id"], selection["name"]


def _search(drive_client: DriveClient, drive_id: Optional[str], cache: dict) -> Optional[dict]:
    """Search folders by name and return the chosen folder node, or None to cancel."""
    query = prompt_folder_search()
    if not query:
        return None
    matches = drive_client.search_folders(query, drive_id=drive_id)
    if not matches:
        print(f"No folders found for '{query}'.")
        return None

    options = []
    for idx, folder in enumerate(matches, start=1):
        path = drive_client.get_folder_path(folder["id"], cache=cache)
        options.append({"name": f"{idx}. {folder['name']} ({path})", "value": folder})
    selection = questionary.select("Found folders:", choices=options + ["Cancel"]).ask()
    if selection in (None, "Cancel"):
        return None
    return selection


def _navigate(drive_client: DriveClient, root_node: dict, drive_id: Optional[str], cache: dict):
    """Browse the folder tree from `root_node`, returning the selection tuple.

    Supports drilling into subfolders, going back up, and an optional name search
    that jumps the cursor to a matching folder. Only returns once the user confirms
    a folder; "Exit" (or Ctrl+C) aborts.
    """
    stack: list = []
    current = root_node
    while True:
        current_path = drive_client.get_folder_path(current["id"], cache=cache)
        subfolders = drive_client.list_subfolders(current["id"], drive_id=drive_id)

        choices: list = ["Use this folder (.)"]
        if stack:
            choices.append("⬆ Go up one level")
        for sub in subfolders:
            choices.append({"name": f"📁 {sub['name']}", "value": sub})
        choices.extend(["🔍 Search by name", "Exit"])

        choice = questionary.select(
            f"Folder: {current_path}\nOpen a subfolder, or use this folder",
            choices=choices,
        ).ask()

        if choice == "Exit" or choice is None:
            raise typer.Exit(code=0)
        if choice == "Use this folder (.)":
            if confirm_selection(current_path):
                return current["id"], current["name"], current_path, drive_id
            continue
        if choice == "⬆ Go up one level":
            current = stack.pop()
            continue
        if choice == "🔍 Search by name":
            match = _search(drive_client, drive_id, cache)
            if match:
                stack.append(current)
                current = match
            continue
        # drill into the chosen subfolder
        stack.append(current)
        current = choice


def pick_folder(drive_client: DriveClient) -> Tuple[str, str, str, Optional[str]]:
    """Interactive location + folder browser starting at the drive root.

    Returns: (folder_id, folder_name, folder_path_display, drive_id)
    where drive_id is None for My Drive folders.
    """
    cache: dict = {}
    drive_id, drive_name = _pick_location(drive_client)
    # "root" is the Drive API alias for the My Drive top level; for a shared drive
    # the root folder id equals the drive id.
    root_node = {"id": drive_id or "root", "name": drive_name or "My Drive"}
    return _navigate(drive_client, root_node, drive_id, cache)


def pick_file(drive_client: DriveClient) -> dict:
    """Interactive search + select a single Google Doc/Sheet (across all drives)."""
    cache: dict = {}
    while True:
        query = prompt_file_search()
        if not query:
            raise typer.Exit(code=0)
        matches = drive_client.search_documents_and_sheets(query)
        if not matches:
            print(f"No files found for '{query}'. Try again.")
            continue

        choices = []
        for idx, file in enumerate(matches, start=1):
            path = drive_client.get_folder_path(file["id"], cache=cache)
            choices.append({"name": f"{idx}. {file['name']} ({path})", "value": file})
        choices.extend(["Search again", "Exit"])
        selection = questionary.select("Found files:", choices=choices).ask()
        if selection == "Exit":
            raise typer.Exit(code=0)
        if selection == "Search again" or selection is None:
            continue
        return selection
