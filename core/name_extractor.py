"""Extract a clean personal name from noisy contact labels."""

from __future__ import annotations

import re


_CJK_RANGE = r"\u4e00-\u9fff"
_CHINESE_NAME_RE = re.compile(rf"^[{_CJK_RANGE}]{{2,4}}$")
_SINGLE_CJK_RE = re.compile(rf"^[{_CJK_RANGE}]$")
_CHINESE_WITH_DOT_RE = re.compile(rf"^[{_CJK_RANGE}]{{1,3}}·[{_CJK_RANGE}]{{1,3}}$")
_CHINESE_FRAGMENT_RE = re.compile(rf"[{_CJK_RANGE}]{{2,4}}")
_BRACKET_SEGMENT_RE = re.compile(r"[\(\（\[【<《][^)\）\]】>》]{0,30}[)\）\]】>》]")
_SPLIT_RE = re.compile(r"[\s,/\\|;；:：\-—_]+")
_EN_NAME_RE = re.compile(r"[A-Za-z][A-Za-z'.-]{1,30}")

_COMMON_SINGLE_SURNAMES = set(
    "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜"
    "戚谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳酆鲍史唐"
    "费廉岑薛雷贺倪汤滕殷罗毕郝安常乐于时傅皮卞齐康伍余元卜顾孟平黄和"
    "穆萧尹姚邵湛汪祁毛禹狄米贝明臧计伏成戴谈宋茅庞熊纪舒屈项祝董梁杜"
    "阮蓝闵席季麻强贾路娄危江童颜郭梅盛林刁钟徐邱骆高夏蔡田樊胡凌霍虞"
    "万支柯昝管卢莫经房裘缪干解应宗丁宣邓郁单杭洪包诸左石崔吉钮龚程嵇"
    "邢滑裴陆荣翁荀羊于惠甄曲家封芮羿储靳汲邴糜松井段富巫乌焦巴弓牧隗"
    "山谷车侯宓蓬全郗班仰秋仲伊宫宁仇栾暴甘钭厉戎祖武符刘景詹束龙叶幸"
    "司韶郜黎蓟薄印宿白怀蒲邰从鄂索咸籍赖卓蔺屠蒙池乔阴郁胥能苍双闻莘"
    "党翟谭贡劳逄姬申扶堵冉宰郦雍郤璩桑桂濮牛寿通边扈燕冀郏浦尚农温别"
    "庄晏柴瞿阎充慕连茹习宦艾鱼容向古易慎戈廖庾终暨居衡步都耿满弘匡国"
    "文寇广禄阙东欧殳沃利蔚越夔隆师巩厍聂晁勾敖融冷訾辛阚简饶空曾沙养"
    "鞠须丰巢关蒯相查后荆红游竺权逯盖益桓公"
)
_COMPOUND_SURNAMES = (
    "欧阳",
    "太史",
    "端木",
    "上官",
    "司马",
    "东方",
    "独孤",
    "南宫",
    "万俟",
    "闻人",
    "夏侯",
    "诸葛",
    "尉迟",
    "公羊",
    "赫连",
    "澹台",
    "皇甫",
    "宗政",
    "濮阳",
    "公冶",
    "太叔",
    "申屠",
    "公孙",
    "慕容",
    "仲孙",
    "钟离",
    "长孙",
    "宇文",
    "司徒",
    "鲜于",
    "司空",
    "闾丘",
    "子车",
    "亓官",
    "司寇",
    "巫马",
    "公西",
    "颛孙",
    "壤驷",
    "公良",
    "漆雕",
    "乐正",
    "宰父",
    "谷梁",
    "拓跋",
    "夹谷",
    "轩辕",
    "令狐",
    "段干",
    "百里",
    "呼延",
    "东郭",
    "南门",
    "羊舌",
    "微生",
    "梁丘",
    "左丘",
    "东门",
    "西门",
    "第五",
)
_COMPOUND_PATTERN = "|".join(sorted(_COMPOUND_SURNAMES, key=len, reverse=True))
_SINGLE_SURNAME_PATTERN = "".join(sorted(_COMMON_SINGLE_SURNAMES))
_SURNAME_NAME_RE = re.compile(
    rf"(?:{_COMPOUND_PATTERN}[{_CJK_RANGE}]{{1,2}}|[{_SINGLE_SURNAME_PATTERN}][{_CJK_RANGE}]{{1,2}})"
)

_METADATA_WORDS = {
    "老师",
    "总监",
    "经理",
    "主任",
    "博士",
    "教授",
    "院长",
    "总裁",
    "老板",
    "同学",
    "同事",
    "客户",
    "校友",
    "学长",
    "学姐",
    "师兄",
    "师姐",
    "先生",
    "女士",
    "小姐",
    "备注",
    "昵称",
    "地区",
    "微信号",
}
_REGION_WORDS = {
    "华东区",
    "华南区",
    "华北区",
    "华中区",
    "西北区",
    "西南区",
    "东北区",
    "北京",
    "上海",
    "天津",
    "重庆",
    "广州",
    "深圳",
    "杭州",
    "南京",
    "苏州",
    "武汉",
    "成都",
    "西安",
    "长沙",
    "郑州",
    "合肥",
    "福州",
    "厦门",
    "青岛",
    "大连",
    "宁波",
    "无锡",
    "东莞",
    "佛山",
    "珠海",
    "中国",
    "美国",
    "英国",
    "德国",
    "法国",
    "日本",
    "韩国",
}
_EXACT_STOPWORDS = _METADATA_WORDS | _REGION_WORDS
_TITLE_SUFFIXES = (
    "老师",
    "总监",
    "经理",
    "主任",
    "博士",
    "教授",
    "院长",
    "总裁",
    "老板",
    "同学",
    "同事",
    "校友",
    "学长",
    "学姐",
    "师兄",
    "师姐",
    "先生",
    "女士",
    "小姐",
    "总",
)
_EN_STOPWORDS = {
    "teacher",
    "manager",
    "director",
    "ceo",
    "cto",
    "cfo",
    "hr",
    "sales",
    "china",
    "beijing",
    "shanghai",
    "guangzhou",
    "shenzhen",
}


def extract_personal_name(text: str | None) -> str:
    """
    Extract a likely pure personal name from a noisy remark/nickname.

    Returns an empty string when no robust candidate can be identified.
    """
    source = _normalize_source(text)
    if not source:
        return ""

    seen: set[str] = set()
    for candidate in _iter_candidates(source):
        normalized = _normalize_candidate(candidate)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        if _is_plausible_name(normalized):
            return normalized
    return ""


def _iter_candidates(source: str):
    # Try full text first.
    yield source

    cleaned = _BRACKET_SEGMENT_RE.sub(" ", source)

    # Extract likely surname-based Chinese names directly from the whole text.
    for match in _SURNAME_NAME_RE.finditer(cleaned):
        yield match.group(0)

    # Then split by separators and inspect each segment.
    for piece in _SPLIT_RE.split(cleaned):
        token = _clean_piece(piece)
        if not token:
            continue
        yield token
        for match in _SURNAME_NAME_RE.finditer(token):
            yield match.group(0)
        for frag in _CHINESE_FRAGMENT_RE.findall(token):
            yield frag

    # Finally attempt latin-name candidates.
    for match in _EN_NAME_RE.finditer(cleaned):
        yield match.group(0)


def _normalize_source(text: str | None) -> str:
    if not text:
        return ""
    normalized = text.strip()
    normalized = normalized.replace("\u200b", "")
    normalized = normalized.replace("\t", " ")
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized


def _clean_piece(piece: str) -> str:
    if not piece:
        return ""
    token = piece.strip()
    token = token.strip("`'\"“”‘’")
    token = token.strip("()（）[]【】{}<>《》")
    token = token.strip(".,，。;；:：!?！？")
    return token


def _normalize_candidate(candidate: str) -> str:
    token = _clean_piece(candidate)
    if not token:
        return ""

    # Drop obvious field labels if present.
    for prefix in ("备注", "昵称", "姓名", "name"):
        if token.lower().startswith(prefix.lower()):
            token = token[len(prefix) :].strip(" -_:：")

    token = _strip_title_suffix(token)
    return _clean_piece(token)


def _strip_title_suffix(token: str) -> str:
    current = token
    changed = True
    while changed:
        changed = False
        for suffix in _TITLE_SUFFIXES:
            if not current.endswith(suffix):
                continue
            candidate = current[: -len(suffix)].strip()
            if not candidate:
                continue
            # Keep stripping only when the remaining token still looks like a name.
            if _CHINESE_NAME_RE.fullmatch(candidate) or _CHINESE_WITH_DOT_RE.fullmatch(
                candidate
            ):
                current = candidate
                changed = True
                break
            if _is_plausible_english_name(candidate):
                current = candidate
                changed = True
                break
    return current


def _is_plausible_name(token: str) -> bool:
    if not token:
        return False
    if token in _EXACT_STOPWORDS:
        return False
    if _looks_like_region(token):
        return False
    if _contains_metadata(token):
        return False
    if _SINGLE_CJK_RE.fullmatch(token):
        return True
    if _CHINESE_WITH_DOT_RE.fullmatch(token):
        return True
    if _CHINESE_NAME_RE.fullmatch(token):
        return _looks_like_chinese_name(token)
    return _is_plausible_english_name(token)


def _contains_metadata(token: str) -> bool:
    for word in _METADATA_WORDS:
        if word in token:
            return True
    return False


def _looks_like_chinese_name(token: str) -> bool:
    if token in _EXACT_STOPWORDS:
        return False
    if _looks_like_region(token):
        return False
    if len(token) == 4 and token[:2] in _COMPOUND_SURNAMES:
        return True
    if token[0] in _COMMON_SINGLE_SURNAMES:
        return True
    # For 2-3 CJK chars, allow as a weak fallback if not obviously metadata.
    return len(token) in {2, 3}


def _is_plausible_english_name(token: str) -> bool:
    if not re.fullmatch(r"[A-Za-z][A-Za-z'.-]{1,30}", token):
        return False
    lowered = token.lower().strip(".-'")
    if lowered in _EN_STOPWORDS:
        return False
    return True


def _looks_like_region(token: str) -> bool:
    if token in _REGION_WORDS:
        return True
    if len(token) <= 4 and token.endswith(("省", "市", "区", "县", "州", "国")):
        return True
    return False
