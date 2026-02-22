import shutil
from pathlib import Path
from uuid import uuid4

from core.models import Contact, MessageTask, TaskStatus
from infra.storage import export_results, load_settings, save_settings


def _make_local_tmp_dir() -> Path:
    """Create a writable local temp directory under data/ for sandboxed runs."""
    root = Path("data") / "_test_tmp"
    root.mkdir(parents=True, exist_ok=True)
    tmp_dir = root / f"storage_{uuid4().hex}"
    tmp_dir.mkdir(parents=True, exist_ok=False)
    return tmp_dir


def test_load_settings_defaults_when_file_missing():
    tmp_dir = _make_local_tmp_dir()
    try:
        path = tmp_dir / "missing.json"
        settings = load_settings(str(path))
        assert "template" in settings
        assert "inter_message_delay" in settings
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def test_save_and_load_settings_roundtrip():
    tmp_dir = _make_local_tmp_dir()
    try:
        path = tmp_dir / "settings.json"
        payload = {"template": "{name}，你好", "inter_message_delay": 0.5}
        save_settings(payload, str(path))
        loaded = load_settings(str(path))
        assert loaded == payload
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def test_export_results_csv():
    tmp_dir = _make_local_tmp_dir()
    try:
        contact = Contact(wx_id="wx-1", remark="赵六", nickname="zl")
        task = MessageTask(
            contact=contact,
            template="{name}，你好",
            rendered_text="赵六，你好",
            status=TaskStatus.SENT,
        )
        output = tmp_dir / "results.csv"
        result_path = export_results([task], str(output))
        assert Path(result_path).exists()
        text = Path(result_path).read_text(encoding="utf-8-sig")
        assert "display_name" in text
        assert "赵六" in text
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
