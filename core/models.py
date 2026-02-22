"""Domain models used across the application."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
from uuid import uuid4

from core.name_extractor import extract_personal_name


DEFAULT_FALLBACK_NAME = "朋友"


class TaskStatus(str, Enum):
    """Lifecycle state of a message task."""

    PENDING = "pending"
    CONFIRMED = "confirmed"
    SENT = "sent"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass(slots=True)
class Contact:
    """A WeChat contact with naming fields used for template rendering."""

    wx_id: Optional[str]
    remark: Optional[str]
    nickname: str
    selected: bool = True
    id: str = field(default_factory=lambda: str(uuid4()))

    @property
    def chat_name(self) -> str:
        """Name used to locate chat target in WeChat search."""
        if self.remark and self.remark.strip():
            return self.remark.strip()
        if self.nickname and self.nickname.strip():
            return self.nickname.strip()
        return DEFAULT_FALLBACK_NAME

    @property
    def display_name(self) -> str:
        """
        Personalized salutation name used for message rendering.

        Preference order:
        1. Extracted pure name from remark
        2. Extracted pure name from nickname
        3. Safe fallback
        """
        if self.remark:
            from_remark = extract_personal_name(self.remark)
            if from_remark:
                return from_remark
        if self.nickname:
            from_nickname = extract_personal_name(self.nickname)
            if from_nickname:
                return from_nickname
        return DEFAULT_FALLBACK_NAME


@dataclass(slots=True)
class MessageTask:
    """The concrete message prepared for one contact."""

    contact: Contact
    template: str
    rendered_text: str
    status: TaskStatus = TaskStatus.PENDING
    error: Optional[str] = None


@dataclass(slots=True)
class SendResult:
    """Aggregate result for one sending session."""

    total: int
    sent: int
    failed: int
    skipped: int
    export_path: str = ""
