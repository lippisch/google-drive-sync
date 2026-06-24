"""Interactive menus powered by questionary."""
from __future__ import annotations

from typing import Dict

import questionary
from rich.console import Console

from gdrive_sync.status import StatusReport

console = Console()

# (option key, human-readable label) shown in the init treatment prompt.
_SYNC_OPTION_LABELS = [
    ("externalize_images", "Externalize embedded images to separate files"),
    ("include_comments", "Include document comments as a '## Comments' section"),
    ("okf_metadata", "Add Open Knowledge Format metadata (front matter + index.md)"),
]


def prompt_uninitialized() -> bool:
    console.print("This folder is not synced to Google Drive.\n")
    choice = questionary.select(
        "What would you like to do?",
        choices=[
            "Initialize sync with a Google Drive folder",
            "Exit",
        ],
    ).ask()
    return choice == "Initialize sync with a Google Drive folder"


def prompt_main_menu(status: StatusReport) -> str:
    status.display()
    console.print()
    choice = questionary.select(
        "What would you like to do?",
        choices=[
            "Sync (pull + push)",
            "Pull only (download changes)",
            "Push only (upload local files)",
            "View details",
            "Exit",
        ],
    ).ask()
    return choice or "Exit"


def prompt_sync_options(defaults: Dict[str, bool]) -> Dict[str, bool]:
    """Ask how documents should be processed. Returns the chosen option flags.

    `defaults` sets which boxes start checked. Aborting (Ctrl+C) falls back to
    `defaults` unchanged.
    """
    choices = [
        questionary.Choice(title=label, value=key, checked=bool(defaults.get(key, False)))
        for key, label in _SYNC_OPTION_LABELS
    ]
    selected = questionary.checkbox(
        "How should documents be processed? (space to toggle, enter to confirm)",
        choices=choices,
    ).ask()
    if selected is None:  # aborted — keep the defaults
        selected = [key for key, _ in _SYNC_OPTION_LABELS if defaults.get(key)]
    return {key: (key in selected) for key, _ in _SYNC_OPTION_LABELS}


def prompt_folder_search() -> str:
    return questionary.text("Search for a Google Drive folder (Ctrl+C to exit):").ask()

def prompt_file_search() -> str:
    return questionary.text("Search for a Google Drive file (Ctrl+C to exit):").ask()


def prompt_select_from_list(header: str, options: list[str]) -> str:
    return questionary.select(header, choices=[*options, "Exit"]).ask()


def confirm_selection(label: str) -> bool:
    return questionary.confirm(f"Selected: {label}\nConfirm?").ask()


def prompt_subfolder_choice(subfolders: list[str]) -> str:
    return questionary.select(
        "Select subfolder or '.' to use this folder",
        choices=[".", *subfolders, ".. (go back)"]
    ).ask()


def prompt_overwrite_action(path: str) -> str:
    return questionary.select(
        f"File '{path}' already exists. What would you like to do?",
        choices=[
            "Overwrite",
            "Keep both (append timestamp)",
            "Quit",
        ],
    ).ask()
