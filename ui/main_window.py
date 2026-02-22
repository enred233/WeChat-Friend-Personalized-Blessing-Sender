"""Main desktop GUI window."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import List

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.contact_provider import ContactProvider
from core.models import Contact, MessageTask, TaskStatus
from core.send_orchestrator import SendOrchestrator, build_tasks
from core.template_engine import render_message
from infra.storage import export_results, load_settings, save_settings
from infra.wechat_automation import WeChatAutomation, WeChatAutomationError


class MainWindow(QMainWindow):
    """Main GUI for loading contacts and sending personalized blessings."""

    def __init__(self) -> None:
        super().__init__()
        self.logger = logging.getLogger(self.__class__.__name__)

        self.automation = WeChatAutomation()
        self.contact_provider = ContactProvider(automation=self.automation)
        self.orchestrator = SendOrchestrator(automation=self.automation)

        self.contacts: List[Contact] = []
        self.tasks: List[MessageTask] = []
        self.row_by_contact_id: dict[str, int] = {}

        self.settings = load_settings()

        self.setWindowTitle("微信群发祝福（备注名个性化）")
        self.resize(1080, 720)
        self._build_ui()
        self._load_from_settings()

    def _build_ui(self) -> None:
        root = QWidget(self)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(12, 12, 12, 12)
        root_layout.setSpacing(10)

        template_row = QHBoxLayout()
        template_label = QLabel("祝福模板（支持 {name}）:")
        self.template_input = QLineEdit()
        template_row.addWidget(template_label)
        template_row.addWidget(self.template_input, 1)
        root_layout.addLayout(template_row)

        button_row = QHBoxLayout()
        self.check_wechat_btn = QPushButton("检测微信")
        self.load_contacts_btn = QPushButton("读取好友")
        self.invert_select_btn = QPushButton("反选")
        self.preview_btn = QPushButton("生成预览")
        self.send_btn = QPushButton("开始发送")
        self.export_btn = QPushButton("导出结果")
        button_row.addWidget(self.check_wechat_btn)
        button_row.addWidget(self.load_contacts_btn)
        button_row.addWidget(self.invert_select_btn)
        button_row.addWidget(self.preview_btn)
        button_row.addWidget(self.send_btn)
        button_row.addWidget(self.export_btn)
        button_row.addStretch(1)
        root_layout.addLayout(button_row)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["发送", "称呼", "备注", "昵称", "消息预览", "状态"]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(
            QAbstractItemView.DoubleClicked
            | QAbstractItemView.SelectedClicked
            | QAbstractItemView.EditKeyPressed
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        root_layout.addWidget(self.table, 1)

        status_row = QHBoxLayout()
        self.status_label = QLabel("状态：就绪")
        status_row.addWidget(self.status_label, 1)
        root_layout.addLayout(status_row)

        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(150)
        root_layout.addWidget(self.log_view, 0)

        self.setCentralWidget(root)
        self._wire_events()

    def _wire_events(self) -> None:
        self.check_wechat_btn.clicked.connect(self.on_check_wechat)
        self.load_contacts_btn.clicked.connect(self.on_load_contacts)
        self.invert_select_btn.clicked.connect(self.on_invert_selection)
        self.preview_btn.clicked.connect(self.on_generate_preview)
        self.send_btn.clicked.connect(self.on_start_send)
        self.export_btn.clicked.connect(self.on_export_results)

    @staticmethod
    def _readonly_item(text: str) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        item.setFlags(
            (item.flags() | Qt.ItemIsEnabled | Qt.ItemIsSelectable) & ~Qt.ItemIsEditable
        )
        return item

    def _load_from_settings(self) -> None:
        template = self.settings.get("template", "{name}，新年快乐，万事顺遂！")
        self.template_input.setText(template)

    def _append_log(self, text: str) -> None:
        now = datetime.now().strftime("%H:%M:%S")
        self.log_view.append(f"[{now}] {text}")
        self.logger.info(text)

    def _set_status(self, text: str) -> None:
        self.status_label.setText(f"状态：{text}")

    def on_check_wechat(self) -> None:
        try:
            self.automation.ensure_wechat_ready()
            self._append_log("微信窗口检测通过。")
            self._set_status("微信已就绪")
        except WeChatAutomationError as exc:
            QMessageBox.critical(self, "微信检测失败", str(exc))
            self._append_log(f"微信检测失败：{exc}")
            self._set_status("微信不可用")

    def on_load_contacts(self) -> None:
        try:
            self._set_status("正在读取好友...")
            QApplication.processEvents()
            self.contacts = self.contact_provider.fetch_contacts()
            self._refresh_contact_table()
            self._append_log(f"读取到 {len(self.contacts)} 位好友。")
            self._set_status(f"已读取 {len(self.contacts)} 位好友")
        except WeChatAutomationError as exc:
            QMessageBox.warning(self, "读取好友失败", str(exc))
            self._append_log(f"读取好友失败：{exc}")
            self._set_status("读取失败")

    def _refresh_contact_table(self) -> None:
        self.table.setRowCount(0)
        self.row_by_contact_id.clear()
        for row, contact in enumerate(self.contacts):
            self.table.insertRow(row)
            self.row_by_contact_id[contact.id] = row

            checkbox_item = QTableWidgetItem()
            checkbox_item.setFlags(
                Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable
            )
            checkbox_item.setCheckState(Qt.Checked if contact.selected else Qt.Unchecked)
            self.table.setItem(row, 0, checkbox_item)

            self.table.setItem(row, 1, self._readonly_item(contact.display_name))
            self.table.setItem(row, 2, self._readonly_item(contact.remark or ""))
            self.table.setItem(row, 3, self._readonly_item(contact.nickname))
            self.table.setItem(row, 4, QTableWidgetItem(""))
            self.table.setItem(row, 5, self._readonly_item("pending"))

        self.table.resizeColumnsToContents()

    def on_invert_selection(self) -> None:
        if not self.contacts:
            QMessageBox.information(self, "提示", "请先读取好友。")
            return
        for row in range(len(self.contacts)):
            item = self.table.item(row, 0)
            if not item:
                continue
            item.setCheckState(Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked)
        self._sync_selected_contacts()
        self._append_log("已执行反选。")

    def _sync_selected_contacts(self) -> None:
        for row, contact in enumerate(self.contacts):
            item = self.table.item(row, 0)
            contact.selected = bool(item and item.checkState() == Qt.Checked)

    def on_generate_preview(self) -> None:
        if not self.contacts:
            QMessageBox.information(self, "提示", "请先读取好友。")
            return
        self._sync_selected_contacts()
        template = self.template_input.text().strip()
        if not template:
            QMessageBox.warning(self, "模板为空", "请输入祝福模板。")
            return
        try:
            self.tasks = build_tasks(self.contacts, template)
        except ValueError as exc:
            QMessageBox.warning(self, "模板错误", str(exc))
            return

        task_by_id = {task.contact.id: task for task in self.tasks}
        for contact in self.contacts:
            row = self.row_by_contact_id[contact.id]
            preview_item = self.table.item(row, 4)
            status_item = self.table.item(row, 5)
            if contact.id in task_by_id:
                task = task_by_id[contact.id]
                preview_item.setText(task.rendered_text)
                status_item.setText(task.status.value)
            else:
                preview_item.setText("")
                status_item.setText("unselected")

        self._append_log(f"已生成 {len(self.tasks)} 条发送预览。")
        self._set_status("预览已生成")
        self.table.resizeColumnsToContents()

    def on_start_send(self) -> None:
        if not self.contacts:
            QMessageBox.information(self, "提示", "请先读取好友。")
            return
        try:
            self.tasks = self._build_tasks_from_table()
        except ValueError as exc:
            QMessageBox.warning(self, "消息错误", str(exc))
            return
        if not self.tasks:
            QMessageBox.information(self, "提示", "请至少选择一位好友。")
            return

        self._append_log("开始逐条发送流程。")
        self._set_status("发送中")

        result = self.orchestrator.run(
            self.tasks,
            confirm_callback=self._confirm_task,
            progress_callback=self._on_task_progress,
        )
        self._append_log(
            f"发送结束：sent={result.sent}, failed={result.failed}, skipped={result.skipped}"
        )
        self._set_status("发送结束")

    def _build_tasks_from_table(self) -> List[MessageTask]:
        """Build send tasks from current table state, including edited preview text."""
        self._sync_selected_contacts()
        template = self.template_input.text().strip()
        existing_by_contact_id = {task.contact.id: task for task in self.tasks}
        prepared_tasks: List[MessageTask] = []

        for contact in self.contacts:
            row = self.row_by_contact_id[contact.id]
            status_item = self.table.item(row, 5)
            if not contact.selected:
                if status_item:
                    status_item.setText("unselected")
                continue

            preview_item = self.table.item(row, 4)
            preview_text = preview_item.text().strip() if preview_item else ""
            if not preview_text:
                if not template:
                    raise ValueError("模板为空且存在空白预览，请先生成预览或手动填写消息。")
                preview_text = render_message(template=template, contact=contact)
                if preview_item:
                    preview_item.setText(preview_text)

            task = existing_by_contact_id.get(contact.id)
            if task is None:
                task = MessageTask(
                    contact=contact,
                    template=template,
                    rendered_text=preview_text,
                    status=TaskStatus.PENDING,
                )
            else:
                task.template = template
                task.rendered_text = preview_text
                task.status = TaskStatus.PENDING
                task.error = None
            prepared_tasks.append(task)

            if status_item:
                status_item.setText(TaskStatus.PENDING.value)

        return prepared_tasks

    def _confirm_task(self, task: MessageTask) -> str:
        dialog = QDialog(self)
        dialog.setWindowTitle("发送确认")
        dialog.resize(600, 380)
        layout = QVBoxLayout(dialog)

        recipient_label = QLabel(f"收件人（搜索用）：{task.contact.chat_name}")
        layout.addWidget(recipient_label)
        if task.contact.chat_name != task.contact.display_name:
            salutation_label = QLabel(f"称呼（模板{{name}}）：{task.contact.display_name}")
            layout.addWidget(salutation_label)

        layout.addWidget(QLabel("发送内容（可编辑）："))
        editor = QTextEdit(dialog)
        editor.setPlainText(task.rendered_text)
        layout.addWidget(editor, 1)

        button_row = QHBoxLayout()
        button_row.addStretch(1)
        send_button = QPushButton("发送")
        skip_button = QPushButton("跳过")
        stop_button = QPushButton("终止流程")
        button_row.addWidget(send_button)
        button_row.addWidget(skip_button)
        button_row.addWidget(stop_button)
        layout.addLayout(button_row)

        decision = {"value": "stop"}

        def _on_send() -> None:
            edited_text = editor.toPlainText().strip()
            if not edited_text:
                QMessageBox.warning(dialog, "消息为空", "发送内容不能为空。")
                return
            task.rendered_text = edited_text
            row = self.row_by_contact_id.get(task.contact.id)
            if row is not None:
                preview_item = self.table.item(row, 4)
                if preview_item:
                    preview_item.setText(edited_text)
            decision["value"] = "send"
            dialog.accept()

        def _on_skip() -> None:
            decision["value"] = "skip"
            dialog.reject()

        def _on_stop() -> None:
            decision["value"] = "stop"
            dialog.reject()

        send_button.clicked.connect(_on_send)
        skip_button.clicked.connect(_on_skip)
        stop_button.clicked.connect(_on_stop)

        dialog.exec()
        return decision["value"]

    def _on_task_progress(self, task: MessageTask, index: int, total: int) -> None:
        row = self.row_by_contact_id.get(task.contact.id)
        if row is not None:
            status_item = self.table.item(row, 5)
            if status_item:
                status_item.setText(task.status.value)
            preview_item = self.table.item(row, 4)
            if preview_item:
                preview_item.setText(task.rendered_text)
        self._set_status(f"发送进度 {index}/{total}")
        if task.status.value == "failed":
            self._append_log(
                f"发送失败：{task.contact.display_name}，错误：{task.error or 'unknown'}"
            )
        QApplication.processEvents()

    def on_export_results(self) -> None:
        if not self.tasks:
            QMessageBox.information(self, "提示", "没有可导出的发送记录。")
            return
        filename = datetime.now().strftime("send_results_%Y%m%d_%H%M%S.csv")
        path = str(Path("data") / filename)
        export_path = export_results(self.tasks, path)
        self._append_log(f"已导出发送结果：{export_path}")
        QMessageBox.information(self, "导出完成", f"导出路径：{export_path}")

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        settings = {
            "template": self.template_input.text().strip(),
            "inter_message_delay": self.settings.get("inter_message_delay", 0.0),
        }
        save_settings(settings)
        event.accept()
