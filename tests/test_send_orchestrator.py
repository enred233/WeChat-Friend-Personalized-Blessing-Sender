from core.models import Contact, TaskStatus
from core.send_orchestrator import SendOrchestrator, build_tasks
from infra.wechat_automation import WeChatAutomationError


class FakeAutomation:
    def __init__(self, should_fail: bool = False):
        self.should_fail = should_fail
        self.opened = []
        self.sent = []

    def open_chat(self, display_name: str) -> None:
        self.opened.append(display_name)
        if self.should_fail:
            raise WeChatAutomationError("open failed")

    def send_text(self, text: str) -> None:
        self.sent.append(text)
        if self.should_fail:
            raise WeChatAutomationError("send failed")


def test_build_tasks_only_for_selected_contacts():
    c1 = Contact(wx_id=None, remark="甲", nickname="a", selected=True)
    c2 = Contact(wx_id=None, remark="乙", nickname="b", selected=False)
    tasks = build_tasks([c1, c2], "{name}，节日快乐")
    assert len(tasks) == 1
    assert tasks[0].contact.display_name == "甲"


def test_send_one_success():
    task = build_tasks(
        [Contact(wx_id=None, remark="甲", nickname="a", selected=True)],
        "{name}，你好",
    )[0]
    automation = FakeAutomation()
    orchestrator = SendOrchestrator(automation=automation)
    sent = orchestrator.send_one(task)
    assert sent.status == TaskStatus.SENT
    assert sent.error is None
    assert automation.opened == ["甲"]


def test_send_one_uses_chat_name_for_lookup():
    task = build_tasks(
        [Contact(wx_id=None, remark="北京-王小明-总监", nickname="wx_01", selected=True)],
        "{name}，你好",
    )[0]
    automation = FakeAutomation()
    orchestrator = SendOrchestrator(automation=automation)
    sent = orchestrator.send_one(task)
    assert sent.status == TaskStatus.SENT
    assert sent.rendered_text == "王小明，你好"
    assert automation.opened == ["北京-王小明-总监"]


def test_send_one_failure():
    task = build_tasks(
        [Contact(wx_id=None, remark="甲", nickname="a", selected=True)],
        "{name}，你好",
    )[0]
    orchestrator = SendOrchestrator(automation=FakeAutomation(should_fail=True))
    sent = orchestrator.send_one(task)
    assert sent.status == TaskStatus.FAILED
    assert "failed" in sent.error


def test_run_respects_skip_and_stop():
    contacts = [
        Contact(wx_id=None, remark="甲", nickname="a", selected=True),
        Contact(wx_id=None, remark="乙", nickname="b", selected=True),
        Contact(wx_id=None, remark="丙", nickname="c", selected=True),
    ]
    tasks = build_tasks(contacts, "{name}，你好")
    orchestrator = SendOrchestrator(automation=FakeAutomation())
    decisions = iter(["send", "skip", "stop"])

    result = orchestrator.run(tasks, confirm_callback=lambda _: next(decisions))

    assert result.total == 3
    assert result.sent == 1
    assert result.skipped == 1
    assert result.failed == 0
    assert tasks[2].status == TaskStatus.PENDING
