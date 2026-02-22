"""Template rendering helpers."""

from __future__ import annotations

import re
from typing import List

from core.models import Contact


NAME_PLACEHOLDER = "{name}"
_PLACEHOLDER_RE = re.compile(r"{([a-zA-Z_][a-zA-Z0-9_]*)}")
_SUPPORTED_FIELDS = {"name"}


def validate_template(template: str) -> List[str]:
    """Return unsupported placeholders found in template."""
    unknown = []
    for field_name in _PLACEHOLDER_RE.findall(template):
        if field_name not in _SUPPORTED_FIELDS:
            unknown.append(field_name)
    return sorted(set(unknown))


def render_message(template: str, contact: Contact) -> str:
    """
    Render one message.

    Rules:
    - Supports placeholder: {name}
    - If template has no {name}, prepend display name for safety.
    """
    stripped = template.strip()
    if not stripped:
        raise ValueError("Template cannot be empty.")

    unsupported = validate_template(stripped)
    if unsupported:
        raise ValueError(
            f"Unsupported placeholders: {', '.join(unsupported)}. "
            "Only {name} is supported."
        )

    name = contact.display_name
    if NAME_PLACEHOLDER in stripped:
        return stripped.replace(NAME_PLACEHOLDER, name)
    return f"{name}，{stripped}"

