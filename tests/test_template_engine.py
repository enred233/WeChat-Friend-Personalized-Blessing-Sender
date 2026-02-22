from core.models import Contact
from core.template_engine import render_message, validate_template


def test_render_message_uses_name_placeholder():
    contact = Contact(wx_id=None, remark="张三", nickname="zs")
    result = render_message("{name}，新年快乐！", contact)
    assert result == "张三，新年快乐！"


def test_render_message_falls_back_to_nickname():
    contact = Contact(wx_id=None, remark=None, nickname="李四")
    result = render_message("{name}，万事顺遂", contact)
    assert result == "李四，万事顺遂"


def test_render_message_extracts_clean_name_from_remark():
    contact = Contact(wx_id=None, remark="华东区-王小明(总监)", nickname="wx_001")
    result = render_message("{name}，节日快乐", contact)
    assert result == "王小明，节日快乐"


def test_render_message_falls_back_when_remark_is_non_name():
    contact = Contact(wx_id=None, remark="上海产品经理", nickname="赵六")
    result = render_message("{name}，万事顺遂", contact)
    assert result == "赵六，万事顺遂"


def test_render_message_prepends_name_when_no_placeholder():
    contact = Contact(wx_id=None, remark="王五", nickname="ww")
    result = render_message("新年快乐", contact)
    assert result == "王五，新年快乐"


def test_validate_template_reports_unknown_placeholders():
    unknown = validate_template("{name}，{city}好运")
    assert unknown == ["city"]
