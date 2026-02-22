"""Contact provider that normalizes contacts from automation backend."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List

from core.models import Contact
from infra.wechat_automation import WeChatAutomation, WeChatAutomationError


@dataclass(slots=True)
class ContactProvider:
    """Fetches and deduplicates contacts."""

    automation: WeChatAutomation

    def fetch_contacts(self) -> List[Contact]:
        """Load contacts from WeChat UI and normalize duplicates."""
        raw_contacts = self.automation.fetch_contacts()
        if not raw_contacts:
            raise WeChatAutomationError(
                "No contacts were found. Ensure WeChat is open and contacts list is visible."
            )
        deduped = list(_dedupe_contacts(raw_contacts))
        deduped.sort(key=lambda c: c.display_name.lower())
        return deduped


def fetch_contacts(automation: WeChatAutomation | None = None) -> List[Contact]:
    """Convenience API for one-shot contact loading."""
    provider = ContactProvider(automation=automation or WeChatAutomation())
    return provider.fetch_contacts()


def _dedupe_contacts(contacts: Iterable[Contact]) -> Iterable[Contact]:
    seen_keys: set[str] = set()
    for contact in contacts:
        key = (
            (contact.wx_id or "").strip().lower(),
            (contact.remark or "").strip().lower(),
            (contact.nickname or "").strip().lower(),
        )
        string_key = "|".join(key)
        if string_key in seen_keys:
            continue
        seen_keys.add(string_key)
        yield contact
