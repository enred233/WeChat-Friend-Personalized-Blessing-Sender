"""Windows WeChat UI automation adapter."""

from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import dataclass, field
from typing import Iterable, List, Optional

from core.models import Contact

try:
    import uiautomation as auto
except Exception:  # pragma: no cover - optional dependency in tests
    auto = None

try:
    import pyperclip
except Exception:  # pragma: no cover - optional dependency in tests
    pyperclip = None

try:
    import cv2
    import numpy as np
    from PIL import ImageGrab
    from rapidocr_onnxruntime import RapidOCR
except Exception:  # pragma: no cover - optional dependency in tests
    cv2 = None
    np = None
    ImageGrab = None
    RapidOCR = None


class WeChatAutomationError(RuntimeError):
    """Raised when WeChat UI automation cannot continue safely."""


def _get_int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _get_float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass(slots=True)
class WeChatAutomationConfig:
    """Tunable automation config."""

    window_name: str = field(
        default_factory=lambda: os.getenv("WECHAT_WINDOW_NAME", "微信")
    )
    contact_tab_name: str = field(
        default_factory=lambda: os.getenv("WECHAT_CONTACT_TAB_NAME", "通讯录")
    )
    max_scroll_rounds: int = field(
        default_factory=lambda: _get_int_env("WECHAT_MAX_SCROLL_ROUNDS", 80)
    )
    scroll_sleep_seconds: float = field(
        default_factory=lambda: _get_float_env("WECHAT_SCROLL_SLEEP_SECONDS", 0.25)
    )
    search_wait_seconds: float = field(
        default_factory=lambda: _get_float_env("WECHAT_SEARCH_WAIT_SECONDS", 0.35)
    )
    contacts_scroll_wheel_times: int = field(
        default_factory=lambda: _get_int_env("WECHAT_CONTACTS_SCROLL_WHEEL_TIMES", 4)
    )
    ocr_no_change_rounds: int = field(
        default_factory=lambda: _get_int_env("WECHAT_OCR_NO_CHANGE_ROUNDS", 4)
    )


class WeChatAutomation:
    """High-level automation operations used by business logic."""

    def __init__(
        self,
        config: Optional[WeChatAutomationConfig] = None,
        backend=None,
    ) -> None:
        self.config = config or WeChatAutomationConfig()
        self._backend = backend or auto
        self._logger = logging.getLogger(self.__class__.__name__)
        self._main_window = None
        self._ocr_engine = None

    def ensure_wechat_ready(self) -> None:
        """Ensure WeChat window exists and is active."""
        window = self._get_main_window(force_refresh=True)
        try:
            window.SetActive()
        except Exception as exc:  # pragma: no cover - depends on desktop state
            raise WeChatAutomationError("Failed to activate WeChat window.") from exc

    def fetch_contacts(self) -> List[Contact]:
        """
        Fetch contacts by crawling visible list items.

        WeChat desktop control ids vary by version, so this method uses
        defensive heuristics and scroll sampling.
        """
        self.ensure_wechat_ready()
        window = self._get_main_window()
        self._open_contacts_tab(window)

        seen_names: dict[str, Contact] = {}
        repeated_signature_count = 0
        last_signature = ""
        empty_rounds = 0

        for _ in range(self.config.max_scroll_rounds):
            visible_names = self._extract_visible_contact_names(window)
            if not visible_names:
                empty_rounds += 1
            else:
                empty_rounds = 0
            for name in visible_names:
                if name not in seen_names:
                    seen_names[name] = Contact(
                        wx_id=None,
                        remark=None,
                        nickname=name,
                        selected=True,
                    )

            signature = "|".join(visible_names[:20])
            if signature == last_signature and signature:
                repeated_signature_count += 1
            else:
                repeated_signature_count = 0
                last_signature = signature

            if repeated_signature_count >= 2:
                break
            # If UIA is consistently empty on this WeChat build, switch to OCR early.
            if empty_rounds >= 3 and not seen_names:
                break
            self._scroll_contacts(window)

        contacts = list(seen_names.values())
        if contacts:
            self._logger.info("Fetched %s contacts via UIA.", len(contacts))
            return contacts

        self._logger.warning(
            "UIA contact extraction returned empty; trying OCR fallback."
        )
        contacts = self._fetch_contacts_via_ocr(window)
        if not contacts:
            raise WeChatAutomationError(
                "Could not extract contacts from WeChat UI. "
                "Please keep the contacts panel open and visible."
            )
        self._logger.info("Fetched %s contacts via OCR fallback.", len(contacts))
        return contacts

    def open_chat(self, display_name: str) -> None:
        """Open chat by searching contact and pressing Enter."""
        if not display_name.strip():
            raise WeChatAutomationError("display_name cannot be empty.")
        self.ensure_wechat_ready()
        window = self._get_main_window()
        try:
            window.SetFocus()
        except Exception:
            pass

        try:
            # Use virtual key combos; avoid literal "^f" / "^a" being typed.
            self._send_ctrl_shortcut("VK_F")
            time.sleep(self.config.search_wait_seconds)

            can_verify_focus = self._supports_focus_inspection(window)
            if can_verify_focus:
                if not self._is_search_input_focused(window):
                    self._focus_search_input(window)
                if not self._is_search_input_focused(window):
                    raise WeChatAutomationError(
                        "Search box is not focused. Aborting to avoid accidental message send."
                    )
            else:
                self._logger.warning(
                    "Cannot inspect WeChat child controls on this build; "
                    "proceeding with keyboard-only search flow."
                )

            self._send_ctrl_shortcut("VK_A")
            self._send_key("VK_DELETE")
            self._set_clipboard_text(display_name)
            self._send_ctrl_shortcut("VK_V")
            time.sleep(self.config.search_wait_seconds)
            if can_verify_focus and not self._is_search_input_focused(window):
                raise WeChatAutomationError(
                    "Search focus lost before confirming target contact."
                )
            self._send_key("VK_RETURN")
            time.sleep(self.config.search_wait_seconds)
        except Exception as exc:  # pragma: no cover - depends on desktop state
            raise WeChatAutomationError(f"Failed to open chat for: {display_name}") from exc

        try:
            window.SetActive()
        except Exception:
            pass

    def send_text(self, text: str) -> None:
        """Paste text into current chat input and send."""
        if not text.strip():
            raise WeChatAutomationError("Message text cannot be empty.")
        self.ensure_wechat_ready()
        window = self._get_main_window()
        self._set_clipboard_text(text)
        try:
            self._focus_message_input(window)
            self._send_ctrl_shortcut("VK_V")
            time.sleep(0.05)
            self._send_key("VK_RETURN")
        except Exception as exc:  # pragma: no cover - depends on desktop state
            raise WeChatAutomationError("Failed to send message text.") from exc

    def _set_clipboard_text(self, text: str) -> None:
        if hasattr(self._backend, "SetClipboardText"):
            self._backend.SetClipboardText(text)
            return
        if pyperclip:
            pyperclip.copy(text)
            return
        raise WeChatAutomationError(
            "Cannot set clipboard text. Install pyperclip or use uiautomation backend."
        )

    def _open_contacts_tab(self, window) -> None:
        try:
            contacts_button = window.ButtonControl(Name=self.config.contact_tab_name)
            if contacts_button.Exists(maxSearchSeconds=0.3):
                contacts_button.Click()
                time.sleep(0.2)
                return
        except Exception:
            pass
        try:
            # Fallback shortcut on many WeChat desktop builds.
            self._send_ctrl_shortcut("VK_2")
            time.sleep(0.3)
            return
        except Exception:
            pass
        self._logger.warning(
            "Could not locate contacts tab button by name; continue with current panel."
        )

    def _scroll_contacts(self, window) -> None:
        focused = False
        for control in self._iter_descendants(window, max_depth=5):
            if getattr(control, "ControlTypeName", "") == "ListControl":
                try:
                    control.SetFocus()
                    focused = True
                    break
                except Exception:
                    continue
        if not focused:
            try:
                window.SetFocus()
            except Exception:
                pass
        self._focus_contacts_list_area(window)
        wheel_down = getattr(self._backend, "WheelDown", None)
        if wheel_down is not None:
            try:
                wheel_times = max(1, int(self.config.contacts_scroll_wheel_times))
                wheel_down(wheel_times, 0.02, 0.05)
                time.sleep(self.config.scroll_sleep_seconds)
                return
            except Exception:
                pass
        self._send_page_down()
        time.sleep(self.config.scroll_sleep_seconds)

    def _focus_contacts_list_area(self, window) -> None:
        """Best-effort click on the left contact list region to receive scroll keys."""
        click_fn = getattr(self._backend, "Click", None)
        if click_fn is None:
            return
        try:
            rect = window.BoundingRectangle
            x = int(rect.left + (rect.width() * 0.24))
            y = int(rect.top + (rect.height() * 0.80))
            click_fn(x, y, 0.05)
            time.sleep(0.06)
        except Exception:
            return

    def _send_page_down(self) -> None:
        """Send a PageDown keystroke in a backend-compatible way."""
        # Some uiautomation versions fail to parse "{PGDN}" in SendKeys.
        try:
            self._send_key("VK_NEXT")
            return
        except Exception:
            pass
        # Fallback for backends that support SendKeys token parsing.
        self._backend.SendKeys("{PageDown}")

    def _send_key(self, key_name: str, wait_time: float = 0.05) -> None:
        """Send one virtual key by name through backend."""
        keys = getattr(self._backend, "Keys", None)
        send_key = getattr(self._backend, "SendKey", None)
        if keys is None or send_key is None or not hasattr(keys, key_name):
            raise WeChatAutomationError(f"Virtual key not supported: {key_name}")
        key_code = getattr(keys, key_name)
        send_key(key_code, wait_time)

    def _send_ctrl_shortcut(self, key_name: str, wait_time: float = 0.05) -> None:
        """Send Ctrl + key using PressKey/ReleaseKey to avoid literal-text issues."""
        keys = getattr(self._backend, "Keys", None)
        press_key = getattr(self._backend, "PressKey", None)
        release_key = getattr(self._backend, "ReleaseKey", None)
        send_key = getattr(self._backend, "SendKey", None)
        if (
            keys is None
            or press_key is None
            or release_key is None
            or send_key is None
            or not hasattr(keys, "VK_CONTROL")
            or not hasattr(keys, key_name)
        ):
            raise WeChatAutomationError(f"Ctrl shortcut not supported: {key_name}")

        ctrl_key = getattr(keys, "VK_CONTROL")
        target_key = getattr(keys, key_name)
        press_key(ctrl_key, wait_time)
        try:
            send_key(target_key, wait_time)
        finally:
            release_key(ctrl_key, wait_time)

    def _is_search_input_focused(self, window) -> bool:
        """Heuristic check: focused edit control is in upper area of WeChat window."""
        focused_getter = getattr(self._backend, "GetFocusedControl", None)
        if focused_getter is None:
            return False
        try:
            focused = focused_getter()
        except Exception:
            return False
        if not focused:
            return False
        if getattr(focused, "ControlTypeName", "") != "EditControl":
            return False
        if getattr(focused, "ProcessId", None) != getattr(window, "ProcessId", None):
            return False

        try:
            wrect = window.BoundingRectangle
            frect = focused.BoundingRectangle
            w_height = max(1, wrect.height())
            center_y = (frect.top + frect.bottom) / 2
            center_x = (frect.left + frect.right) / 2
            in_upper = center_y <= wrect.top + (w_height * 0.6)
            in_left_or_center = center_x <= wrect.left + (wrect.width() * 0.8)
            return bool(in_upper and in_left_or_center)
        except Exception:
            return False

    def _supports_focus_inspection(self, window) -> bool:
        """Whether this WeChat build exposes enough UIA details for safe focus checks."""
        focused_getter = getattr(self._backend, "GetFocusedControl", None)
        if focused_getter is None:
            return False
        try:
            focused = focused_getter()
            if focused and getattr(focused, "ControlTypeName", "") != "WindowControl":
                return True
        except Exception:
            return False

        # Fallback signal: whether EditControl descendants are discoverable at all.
        for control in self._iter_descendants(window, max_depth=5):
            if getattr(control, "ControlTypeName", "") == "EditControl":
                return True
        return False

    def _focus_search_input(self, window) -> None:
        """Best-effort focus on a top-area EditControl likely to be search box."""
        candidates = []
        try:
            wrect = window.BoundingRectangle
            top_limit = wrect.top + (wrect.height() * 0.65)
        except Exception:
            top_limit = None

        for control in self._iter_descendants(window, max_depth=7):
            if getattr(control, "ControlTypeName", "") != "EditControl":
                continue
            try:
                rect = control.BoundingRectangle
                center_y = (rect.top + rect.bottom) / 2
                if top_limit is not None and center_y > top_limit:
                    continue
                candidates.append((center_y, control))
            except Exception:
                continue

        for _, candidate in sorted(candidates, key=lambda item: item[0]):
            try:
                candidate.Click()
                candidate.SetFocus()
                time.sleep(0.08)
                if self._is_search_input_focused(window):
                    return
            except Exception:
                continue

    def _focus_message_input(self, window) -> None:
        """Best-effort focus on a bottom-area EditControl likely to be chat input."""
        chosen = None
        best_y = -1.0
        try:
            wrect = window.BoundingRectangle
            bottom_start = wrect.top + (wrect.height() * 0.45)
        except Exception:
            bottom_start = None

        for control in self._iter_descendants(window, max_depth=7):
            if getattr(control, "ControlTypeName", "") != "EditControl":
                continue
            try:
                rect = control.BoundingRectangle
                center_y = (rect.top + rect.bottom) / 2
                if bottom_start is not None and center_y < bottom_start:
                    continue
                if center_y > best_y:
                    best_y = center_y
                    chosen = control
            except Exception:
                continue

        if chosen is None:
            return
        try:
            chosen.Click()
            chosen.SetFocus()
            time.sleep(0.05)
        except Exception:
            return

    def _extract_visible_contact_names(self, window) -> List[str]:
        names: list[str] = []
        blocklist = {
            "微信",
            "聊天",
            "通讯录",
            "收藏",
            "文件传输助手",
            "搜索",
            "更多功能",
            "发送",
        }
        for control in self._iter_descendants(window, max_depth=6):
            ctype = getattr(control, "ControlTypeName", "")
            if ctype not in {"ListItemControl", "TextControl"}:
                continue
            name = (getattr(control, "Name", "") or "").strip()
            if not name or name in blocklist:
                continue
            if self._looks_like_ui_label(name):
                continue
            if name not in names:
                names.append(name)
        return names

    def _fetch_contacts_via_ocr(self, window) -> List[Contact]:
        """Fallback: OCR contact names from left contact list area."""
        seen_names: dict[str, Contact] = {}
        stagnant_rounds = 0
        stagnant_limit = max(12, min(30, int(self.config.max_scroll_rounds * 0.2)))
        last_page_signature = ""
        no_change_rounds = 0
        min_rounds_before_bottom_check = max(
            12, min(30, int(self.config.max_scroll_rounds * 0.2))
        )

        for round_index in range(self.config.max_scroll_rounds):
            visible_names, page_signature = self._extract_visible_contact_names_ocr_with_signature(
                window
            )
            new_count = 0
            for name in visible_names:
                if name in seen_names:
                    continue
                seen_names[name] = Contact(
                    wx_id=None,
                    remark=None,
                    nickname=name,
                    selected=True,
                )
                new_count += 1

            if new_count == 0:
                stagnant_rounds += 1
            else:
                stagnant_rounds = 0
            if page_signature and page_signature == last_page_signature:
                no_change_rounds += 1
            else:
                no_change_rounds = 0
                last_page_signature = page_signature

            no_change_limit = max(2, int(self.config.ocr_no_change_rounds))
            if no_change_rounds >= no_change_limit and seen_names:
                # Early unchanged pages may indicate scroll focus loss rather than true bottom.
                if round_index + 1 >= min_rounds_before_bottom_check:
                    break
                self._focus_contacts_list_area(window)
                self._send_page_down()
                time.sleep(self.config.scroll_sleep_seconds)
                no_change_rounds = 0
                continue
            if stagnant_rounds >= stagnant_limit and seen_names:
                break

            self._scroll_contacts(window)

        contacts = list(seen_names.values())
        contacts.sort(key=lambda c: c.display_name.lower())
        return contacts

    def _extract_visible_contact_names_ocr(self, window) -> List[str]:
        """OCR names in left panel where contacts are rendered."""
        names, _ = self._extract_visible_contact_names_ocr_with_signature(window)
        return names

    def _extract_visible_contact_names_ocr_with_signature(
        self, window
    ) -> tuple[List[str], str]:
        """OCR names and a coarse page signature for end-of-list detection."""
        image = self._capture_window_image(window)
        if image is None:
            return [], ""
        if image.shape[0] < 50 or image.shape[1] < 50:
            return [], ""

        height, width = image.shape[:2]
        # Crop left contact list region:
        # - exclude side icon rail and right profile detail panel.
        x1 = int(width * 0.14)
        x2 = int(width * 0.52)
        y1 = int(height * 0.56)
        y2 = int(height * 0.99)
        if x2 <= x1 or y2 <= y1:
            return [], ""

        crop = image[y1:y2, x1:x2]
        page_signature = self._compute_image_signature(crop)
        try:
            ocr = self._get_ocr_engine()
            result, _ = ocr(crop)
        except Exception as exc:
            self._logger.warning("OCR extraction failed: %s", exc)
            return [], page_signature
        if not result:
            return [], page_signature

        names: list[str] = []
        for item in result:
            try:
                _, raw_text, score = item
            except Exception:
                continue
            try:
                score_value = float(score)
            except Exception:
                score_value = 0.0
            if score_value < 0.55:
                continue
            text = self._normalize_ocr_text(raw_text)
            if not self._is_possible_contact_name(text):
                continue
            if text not in names:
                names.append(text)
        return names, page_signature

    @staticmethod
    def _compute_image_signature(image) -> str:
        """
        Compute a stable lightweight signature for page-change detection.

        Uses average hash on a downsampled grayscale image to reduce OCR noise impact.
        """
        if cv2 is None or np is None:
            return ""
        try:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            thumb = cv2.resize(gray, (24, 24), interpolation=cv2.INTER_AREA)
            mean = float(thumb.mean())
            bits = (thumb >= mean).astype(np.uint8).flatten()
            # Convert 576 bits to compact hex string.
            padded = np.pad(bits, (0, (8 - len(bits) % 8) % 8), constant_values=0)
            packed = np.packbits(padded)
            return packed.tobytes().hex()
        except Exception:
            return ""

    def _capture_window_image(self, window):
        """Capture current WeChat window as BGR ndarray for OCR."""
        if ImageGrab is None or np is None or cv2 is None:
            return None
        try:
            rect = window.BoundingRectangle
            bbox = (rect.left, rect.top, rect.right, rect.bottom)
            image_rgb = ImageGrab.grab(bbox=bbox, all_screens=True)
            image_np = np.array(image_rgb)
            if image_np.ndim != 3:
                return None
            return cv2.cvtColor(image_np, cv2.COLOR_RGB2BGR)
        except Exception as exc:
            self._logger.warning("Window capture failed: %s", exc)
            return None

    def _get_ocr_engine(self):
        """Lazily initialize OCR engine."""
        if self._ocr_engine is not None:
            return self._ocr_engine
        if RapidOCR is None:
            raise WeChatAutomationError(
                "OCR fallback is unavailable. Install rapidocr_onnxruntime."
            )
        self._ocr_engine = RapidOCR()
        return self._ocr_engine

    @staticmethod
    def _normalize_ocr_text(text: str) -> str:
        if not text:
            return ""
        normalized = text.strip()
        normalized = normalized.replace("\u200b", "")
        # Keep meaningful internal spaces for names like "Aster Cat".
        normalized = re.sub(r"\s+", " ", normalized)
        normalized = normalized.strip("›》>·\"'“”‘’`")
        normalized = normalized.strip("，,.;:。")
        normalized = normalized.strip("()[]{}<>【】「」『』")
        return normalized.strip()

    @staticmethod
    def _is_possible_contact_name(text: str) -> bool:
        if not text:
            return False
        if len(text) < 2 or len(text) > 32:
            return False
        if re.fullmatch(r"[A-Za-z]", text):
            return False
        if re.fullmatch(r"\d+", text):
            return False
        if re.search(r"[\"'“”‘’`]", text):
            return False
        if re.search(r"[，,;；:：]", text):
            return False
        if text[0] in "()[]{}<>【】「」『』":
            return False

        blocked_keywords = (
            "搜索",
            "通讯录",
            "管理",
            "新的朋友",
            "公众号",
            "服务号",
            "视频号",
            "企业微信",
            "我的企业",
            "联系人",
            "朋友圈",
            "共同群聊",
            "个性签名",
            "来源",
            "通过群聊添加",
            "发消息",
            "语音聊天",
            "视频聊天",
            "微信号",
            "昵称",
            "地区",
            "备注",
            "标签",
        )
        if any(keyword in text for keyword in blocked_keywords):
            return False
        if text.endswith("个"):
            return False
        return True

    @staticmethod
    def _looks_like_ui_label(text: str) -> bool:
        # Heuristics to avoid non-contact UI labels.
        if len(text) > 32:
            return True
        bad_keywords = (
            "微信号",
            "设置",
            "管理",
            "新建",
            "公众号",
            "小程序",
            "视频号",
        )
        return any(keyword in text for keyword in bad_keywords)

    def _get_main_window(self, force_refresh: bool = False):
        if self._backend is None:
            raise WeChatAutomationError(
                "uiautomation is not available. Install dependency first."
            )
        if self._main_window is not None and not force_refresh:
            return self._main_window

        window = None
        try:
            window = self._backend.WindowControl(
                searchDepth=1, Name=self.config.window_name
            )
            if not self._is_usable_window(window):
                window = None
        except Exception:
            window = None

        if window is None:
            try:
                window = self._backend.WindowControl(
                    searchDepth=1, RegexName=f".*{self.config.window_name}.*"
                )
                if not self._is_usable_window(window):
                    window = None
            except Exception:
                window = None

        if window is None:
            # Fallback: enumerate top-level windows and pick a visible candidate.
            try:
                root = self._backend.GetRootControl()
                candidates = []
                for child in root.GetChildren():
                    name = (getattr(child, "Name", "") or "").strip()
                    if self.config.window_name not in name:
                        continue
                    if self._is_usable_window(child):
                        rect = child.BoundingRectangle
                        area = rect.width() * rect.height()
                        candidates.append((area, child))
                if candidates:
                    candidates.sort(key=lambda item: item[0], reverse=True)
                    window = candidates[0][1]
            except Exception:
                window = None

        if window is None:
            raise WeChatAutomationError(
                "Could not find a visible WeChat main window. "
                "Please open WeChat main window (not tray-only) and log in."
            )
        self._main_window = window
        return window

    def _is_usable_window(self, window) -> bool:
        """Check if window exists and has a visible, non-trivial geometry."""
        try:
            if not window.Exists(maxSearchSeconds=0.8):
                return False
            rect = window.BoundingRectangle
            if rect.width() <= 200 or rect.height() <= 200:
                return False
            if getattr(window, "IsOffscreen", False):
                return False
            return True
        except Exception:
            return False

    def _iter_descendants(self, control, max_depth: int = 5) -> Iterable:
        queue = [(control, 0)]
        while queue:
            current, depth = queue.pop(0)
            if depth >= max_depth:
                continue
            children = []
            try:
                children = current.GetChildren()
            except Exception:
                children = []
            for child in children:
                yield child
                queue.append((child, depth + 1))
