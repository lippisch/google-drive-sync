"""Render Google Doc comments into a Markdown appendix.

Comments are fetched separately from the document export (Drive Comments API).
This formats them into a `## Comments` section appended to the exported Markdown,
each comment showing the text it was anchored to so an LLM (or a reader) can tell
what it refers to without precise inline positioning.
"""
from __future__ import annotations

from typing import Any, Dict, List


def _date(value: str) -> str:
    # createdTime is RFC3339 (e.g. "2026-06-20T14:33:00.123Z"); keep the date part.
    return (value or "")[:10]


def _author(obj: Dict[str, Any]) -> str:
    return (obj.get("author") or {}).get("displayName") or "Unknown"


def format_comments(comments: List[Dict[str, Any]]) -> str:
    """Render comments as a `## Comments` appendix. Empty string if there are none."""
    if not comments:
        return ""

    # Two leading blank lines guarantee a blank line before the `---`, regardless of
    # how the document body ended — otherwise `text\n---` renders as a setext heading.
    lines: List[str] = ["", "", "---", "", "## Comments", ""]
    for idx, comment in enumerate(comments, start=1):
        resolved = " [resolved]" if comment.get("resolved") else ""
        lines.append(f"### {idx}. {_author(comment)} — {_date(comment.get('createdTime', ''))}{resolved}")

        quote = (comment.get("quotedFileContent") or {}).get("value")
        if quote:
            # Collapse whitespace so the quote stays a single blockquote line.
            lines.append(f'> "{" ".join(quote.split())}"')

        lines.append("")
        body = (comment.get("content") or "").strip()
        lines.append(body if body else "_(no text)_")

        # Replies as a Markdown bullet list (with a blank line before it so it
        # renders as a list rather than collapsing into the body paragraph).
        replies = []
        for reply in comment.get("replies", []):
            text = " ".join((reply.get("content") or "").split())
            if not text:
                continue  # bare resolve/reopen actions carry no text
            replies.append(
                f"- **{_author(reply)}** ({_date(reply.get('createdTime', ''))}): {text}"
            )
        if replies:
            lines.append("")
            lines.extend(replies)

        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
