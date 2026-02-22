from core.name_extractor import extract_personal_name


def test_extract_name_from_remark_with_region_and_title():
    assert extract_personal_name("华北区-张三（总监）") == "张三"


def test_extract_name_from_plain_name():
    assert extract_personal_name("曹树焓") == "曹树焓"


def test_extract_name_from_english_token():
    assert extract_personal_name("Aster-德国") == "Aster"


def test_extract_name_returns_empty_for_non_name_only_metadata():
    assert extract_personal_name("上海产品经理") == ""
