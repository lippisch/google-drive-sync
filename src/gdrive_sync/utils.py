"""Utility functions for gdrive-sync."""
from __future__ import annotations

import re


def sanitize_filename(filename: str) -> str:
    """
    Sanitize a filename by replacing problematic filesystem characters with dashes.
    
    Replaces the following characters with dashes:
    - / (forward slash) - directory separator on Unix
    - \ (backslash) - directory separator on Windows
    - : (colon) - problematic on macOS and Windows
    - * (asterisk) - wildcard character
    - ? (question mark) - wildcard character
    - " (double quote) - problematic on Windows
    - < (less than) - problematic on Windows
    - > (greater than) - problematic on Windows
    - | (pipe) - problematic on Windows
    
    Args:
        filename: The original filename from Google Drive
        
    Returns:
        A sanitized filename safe for all filesystems
    """
    sanitized = re.sub(r'[/\\:*?"<>|]', '-', filename)
    sanitized = re.sub(r'-+', '-', sanitized)
    sanitized = sanitized.strip('-').strip()
    
    if not sanitized:
        return "unnamed"
    
    return sanitized
