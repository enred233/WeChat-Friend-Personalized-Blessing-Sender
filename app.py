"""Application entry point."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from infra.logger import configure_logging


def _load_local_env(path: str = ".env") -> None:
    """Load simple KEY=VALUE pairs from local .env file if present."""
    env_path = Path(path)
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


def main() -> int:
    """Run desktop app."""
    from PySide6.QtWidgets import QApplication

    from ui.main_window import MainWindow

    _load_local_env()
    configure_logging()
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
