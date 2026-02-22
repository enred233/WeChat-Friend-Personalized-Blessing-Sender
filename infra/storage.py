"""Persistence helpers for settings and send results."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, Iterable

from core.models import MessageTask


def load_settings(path: str = "data/settings.json") -> Dict[str, Any]:
    """Load app settings from JSON, returning defaults when absent."""
    file_path = Path(path)
    if not file_path.exists():
        return {
            "template": "{name}，新年快乐，万事顺遂！",
            "inter_message_delay": 0.0,
        }
    with file_path.open("r", encoding="utf-8") as fp:
        return json.load(fp)


def save_settings(settings: Dict[str, Any], path: str = "data/settings.json") -> None:
    """Persist app settings to JSON file."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("w", encoding="utf-8") as fp:
        json.dump(settings, fp, ensure_ascii=False, indent=2)


def export_results(tasks: Iterable[MessageTask], path: str) -> str:
    """Export send results to CSV encoded as UTF-8 BOM."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(
            fp,
            fieldnames=[
                "contact_id",
                "display_name",
                "remark",
                "nickname",
                "rendered_text",
                "status",
                "error",
            ],
        )
        writer.writeheader()
        for task in tasks:
            writer.writerow(
                {
                    "contact_id": task.contact.id,
                    "display_name": task.contact.display_name,
                    "remark": task.contact.remark or "",
                    "nickname": task.contact.nickname,
                    "rendered_text": task.rendered_text,
                    "status": task.status.value,
                    "error": task.error or "",
                }
            )
    return str(file_path.resolve())

