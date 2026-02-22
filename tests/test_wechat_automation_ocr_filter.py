from infra.wechat_automation import WeChatAutomation

try:
    import cv2
    import numpy as np
except Exception:  # pragma: no cover
    cv2 = None
    np = None


def test_normalize_ocr_text():
    assert WeChatAutomation._normalize_ocr_text(" 》 Aster 母 ") == "Aster 母"
    assert WeChatAutomation._normalize_ocr_text("\u200b白欣 财金") == "白欣 财金"


def test_normalize_ocr_text_collapses_redundant_whitespace():
    assert WeChatAutomation._normalize_ocr_text("Aster   Cat") == "Aster Cat"


def test_is_possible_contact_name_accepts_common_names():
    assert WeChatAutomation._is_possible_contact_name("Arrebol-殷志强")
    assert WeChatAutomation._is_possible_contact_name("白欣财金")


def test_is_possible_contact_name_rejects_ui_labels():
    assert not WeChatAutomation._is_possible_contact_name("通讯录管理")
    assert not WeChatAutomation._is_possible_contact_name("联系人")
    assert not WeChatAutomation._is_possible_contact_name("共同群聊")
    assert not WeChatAutomation._is_possible_contact_name("发消息")


def test_is_possible_contact_name_rejects_counts_and_short_noise():
    assert not WeChatAutomation._is_possible_contact_name("432")
    assert not WeChatAutomation._is_possible_contact_name("10个")
    assert not WeChatAutomation._is_possible_contact_name("A")


def test_compute_image_signature_is_stable():
    if cv2 is None or np is None:
        return
    img = np.zeros((32, 32, 3), dtype=np.uint8)
    sig1 = WeChatAutomation._compute_image_signature(img)
    sig2 = WeChatAutomation._compute_image_signature(img.copy())
    assert sig1
    assert sig1 == sig2
