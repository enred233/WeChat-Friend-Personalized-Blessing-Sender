"""Message task creation and sending orchestration."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Iterable, List, Literal, Optional

from core.models import Contact, MessageTask, SendResult, TaskStatus
from core.template_engine import render_message
from infra.wechat_automation import WeChatAutomation, WeChatAutomationError


SendDecision = Literal["send", "skip", "stop"]
ConfirmCallback = Callable[[MessageTask], SendDecision]
ProgressCallback = Callable[[MessageTask, int, int], None]


def build_tasks(contacts: Iterable[Contact], template: str) -> List[MessageTask]:
    """Build tasks for selected contacts only."""
    tasks: List[MessageTask] = []
    for contact in contacts:
        if not contact.selected:
            continue
        tasks.append(
            MessageTask(
                contact=contact,
                template=template,
                rendered_text=render_message(template=template, contact=contact),
            )
        )
    return tasks


@dataclass(slots=True)
class SendOrchestrator:
    """Coordinates per-contact send flow with manual confirmations."""

    automation: WeChatAutomation
    inter_message_delay: float = 0.0

    def send_one(self, task: MessageTask) -> MessageTask:
        """Send one rendered message through WeChat automation."""
        try:
            self.automation.open_chat(task.contact.chat_name)
            self.automation.send_text(task.rendered_text)
            task.status = TaskStatus.SENT
            task.error = None
        except WeChatAutomationError as exc:
            task.status = TaskStatus.FAILED
            task.error = str(exc)
        return task

    def run(
        self,
        tasks: List[MessageTask],
        confirm_callback: ConfirmCallback,
        progress_callback: Optional[ProgressCallback] = None,
    ) -> SendResult:
        """Execute sending loop until all tasks processed or stopped."""
        total = len(tasks)
        for index, task in enumerate(tasks, start=1):
            decision = confirm_callback(task)
            if decision == "stop":
                break
            if decision == "skip":
                task.status = TaskStatus.SKIPPED
            else:
                task.status = TaskStatus.CONFIRMED
                self.send_one(task)
                if self.inter_message_delay > 0:
                    time.sleep(self.inter_message_delay)
            if progress_callback:
                progress_callback(task, index, total)

        sent = sum(1 for task in tasks if task.status == TaskStatus.SENT)
        failed = sum(1 for task in tasks if task.status == TaskStatus.FAILED)
        skipped = sum(1 for task in tasks if task.status == TaskStatus.SKIPPED)
        return SendResult(
            total=total,
            sent=sent,
            failed=failed,
            skipped=skipped,
        )


def send_one(task: MessageTask, automation: WeChatAutomation) -> MessageTask:
    """Convenience API for one-shot send."""
    orchestrator = SendOrchestrator(automation=automation)
    return orchestrator.send_one(task)
