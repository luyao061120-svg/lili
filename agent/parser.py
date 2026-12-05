import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

CN_NUM = {
    "零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
}
WEEKDAY_MAP = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}


@dataclass
class ParsedTask:
    title: str
    duration_min: int = 30
    deadline: str = ""
    priority: int = 2
    needs_clarification: bool = False
    question: str = ""
    raw: str = ""
    matched_deadline: str = ""
    matched_duration: str = ""
    fuzzy: bool = False
    notes: list[str] = field(default_factory=list)
    source: str = "rule"


def _cn_to_int(text: str) -> int:
    if text.isdigit():
        return int(text)
    if text == "十":
        return 10
    if "十" in text:
        left, right = text.split("十", 1)
        tens = CN_NUM.get(left, 1) if left else 1
        ones = CN_NUM.get(right, 0) if right else 0
        return tens * 10 + ones
    return CN_NUM.get(text, 0)


def _end_of_day(d: date) -> datetime:
    return datetime.combine(d, time(23, 59))


def _extract_duration(text: str) -> tuple[int, str]:
    patterns = [
        (r"(?:一|1)\s*个?\s*半\s*小时", lambda m: 90),
        (r"半\s*个?\s*小时", lambda m: 30),
        (r"(\d+(?:\.\d+)?)\s*个?\s*小时", lambda m: int(float(m.group(1)) * 60)),
        (r"([一二两三四五六七八九十]+)\s*个?\s*小时", lambda m: _cn_to_int(m.group(1)) * 60),
        (r"(\d+)\s*(?:分钟|min)", lambda m: int(m.group(1))),
        (r"([一二两三四五六七八九十]+)\s*分钟", lambda m: _cn_to_int(m.group(1))),
        (r"(\d+(?:\.\d+)?)\s*h\b", lambda m: int(float(m.group(1)) * 60)),
    ]
    for pattern, fn in patterns:
        m = re.search(pattern, text, flags=re.IGNORECASE)
        if m:
            return max(5, fn(m)), m.group(0)
    return 30, ""


def _extract_date_part(text: str, now: datetime) -> tuple[date | None, str]:
    # 12月10日 / 12月10号
    m = re.search(r"(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]?", text)
    if m:
        month, day = int(m.group(1)), int(m.group(2))
        try:
            d = date(now.year, month, day)
            if d < now.date():
                d = date(now.year + 1, month, day)
            return d, m.group(0)
        except ValueError:
            pass

    # 12/10
    m = re.search(r"(?<!\d)(\d{1,2})\s*/\s*(\d{1,2})(?!\d)", text)
    if m:
        month, day = int(m.group(1)), int(m.group(2))
        try:
            d = date(now.year, month, day)
            if d < now.date():
                d = date(now.year + 1, month, day)
            return d, m.group(0)
        except ValueError:
            pass

    # 大后天 / 后天 / 明天 / 今天
    for word, offset in [("大后天", 3), ("后天", 2), ("明天", 1), ("今天", 0)]:
        if word in text:
            return now.date() + timedelta(days=offset), word

    # 三天后 / 一周后
    m = re.search(r"(\d+|[一二两三四五六七八九十]+)\s*天\s*(?:后|之后)", text)
    if m:
        return now.date() + timedelta(days=_cn_to_int(m.group(1))), m.group(0)
    m = re.search(r"(?:一|1)\s*(?:周|星期|礼拜)\s*(?:后|之后)", text)
    if m:
        return now.date() + timedelta(days=7), m.group(0)

    # 月底
    if "月底" in text:
        if now.month == 12:
            d = date(now.year, 12, 31)
        else:
            d = date(now.year, now.month + 1, 1) - timedelta(days=1)
        return d, "月底"

    # 下周三 / 这周五 / 周三
    m = re.search(r"(下|这|本)?\s*(?:周|星期|礼拜)\s*([一二三四五六日天])", text)
    if m:
        prefix, wd = m.group(1), m.group(2)
        target = WEEKDAY_MAP[wd]
        if prefix == "下":
            days_ahead = (7 - now.weekday()) + target
        else:
            days_ahead = target - now.weekday()
            if days_ahead < 0:
                days_ahead += 7
        return now.date() + timedelta(days=days_ahead), m.group(0)

    return None, ""


def _extract_time_part(text: str) -> tuple[int, int, str] | None:
    m = re.search(r"(\d{1,2})\s*[点:：]\s*(\d{1,2})?", text)
    if not m:
        return None
    hour = int(m.group(1))
    minute = int(m.group(2)) if m.group(2) else 0
    if minute > 59 or hour > 23:
        return None
    prefix = text[max(0, m.start() - 3):m.start()]
    if any(w in prefix for w in ["下午", "晚上", "傍晚"]) and hour < 12:
        hour += 12
    if "中午" in prefix and hour < 11:
        hour += 12
    return hour, minute, m.group(0)


def _deadline_from_text(text: str, now: datetime) -> tuple[str, str, bool, list[str]]:
    notes: list[str] = []
    d, matched_date = _extract_date_part(text, now)
    t = _extract_time_part(text)

    def _consume_before(matched: str) -> str:
        if not matched:
            return matched
        pos = text.find(matched) + len(matched)
        if pos < len(text) and text[pos] == "前":
            return matched + "前"
        return matched

    matched_date = _consume_before(matched_date)
    if t is not None:
        t = (t[0], t[1], _consume_before(t[2]))

    fuzzy_words = ["尽快", "有空", "最近", "改天", "过几天", "有时间", "之后再说"]
    fuzzy = any(w in text for w in fuzzy_words) and d is None

    if d is None and t is None:
        if fuzzy:
            return "", "", True, notes
        notes.append("未识别到明确截止时间，默认按今天处理")
        return _end_of_day(now.date()).strftime("%Y-%m-%d %H:%M"), "", True, notes

    if d is None and t is not None:
        hour, minute, matched_time = t
        candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= now:
            candidate += timedelta(days=1)
            notes.append("该时间点已过，截止时间顺延到明天")
        return candidate.strftime("%Y-%m-%d %H:%M"), matched_time, False, notes

    assert d is not None
    hour, minute = 23, 59
    matched_time = ""
    if t is not None:
        hour, minute, matched_time = t
    deadline = datetime.combine(d, time(hour, minute))
    if deadline < now:
        notes.append("识别到的截止时间已经过去，请确认是否需要顺延")
    matched = " ".join(x for x in [matched_date, matched_time] if x)
    return deadline.strftime("%Y-%m-%d %H:%M"), matched, False, notes


def parse_task(text: str, now: datetime | None = None) -> ParsedTask:
    now = now or datetime.now()
    raw = (text or "").strip()
    if not raw:
        return ParsedTask(title="", needs_clarification=True, question="请告诉我你想安排什么事情。", raw=raw)

    duration, matched_duration = _extract_duration(raw)
    deadline, matched_deadline, fuzzy, notes = _deadline_from_text(raw, now)

    high_words = ["重要", "紧急", "必须", "一定要", "关键", "马上", "尽快", "截止", "优先", "不能拖"]
    low_words = ["不急", "有空", "顺便", "可选", "低优先级", "有时间"]
    priority = 2
    if any(w in raw for w in high_words):
        priority = 3
    elif any(w in raw for w in low_words):
        priority = 1

    title = raw
    for piece in [matched_deadline, matched_duration]:
        if piece:
            title = title.replace(piece, " ")
    for word in high_words + low_words + ["大概", "大约", "左右", "之前", "帮我记一下", "帮我记", "记一下", "帮我", "请", "记得", "提醒我", "安排"]:
        title = title.replace(word, " ")
    title = re.sub(r"[，。！？、；：,.!?;:]+", " ", title)
    title = re.sub(r"\s+", " ", title).strip(" 的")
    if len(title) < 2:
        title = raw

    needs_clarification = fuzzy or not deadline
    question = ""
    if fuzzy:
        question = "这件事希望什么时候前完成？可以告诉我具体日期，比如“明天18点前”。"
    elif not deadline:
        question = "要不要给它定一个截止时间？比如“本周五18点前”。"

    return ParsedTask(
        title=title,
        duration_min=duration,
        deadline=deadline,
        priority=priority,
        needs_clarification=needs_clarification,
        question=question,
        raw=raw,
        matched_deadline=matched_deadline,
        matched_duration=matched_duration,
        fuzzy=fuzzy,
        notes=notes,
    )


def _clean_json(text: str) -> str:
    s = (text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    start, end = s.find("{"), s.rfind("}")
    if start >= 0 and end > start:
        s = s[start:end + 1]
    return s


def _normalize_deadline(value, now: datetime) -> str:
    if value in (None, ""):
        return ""
    s = str(value).strip().replace("T", " ")
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return ""
    if len(s) <= 10:
        dt = datetime.combine(dt.date(), time(23, 59))
    if dt.date() < now.date():
        return ""
    return dt.strftime("%Y-%m-%d %H:%M")


def parse_task_ai(text: str, llm=None, now: datetime | None = None) -> ParsedTask:
    """优先用大模型解析一句话任务，失败时退回本地规则。

    规则解析始终先跑一遍，作为缺省值和兜底，保证没有 Key 或模型出错时主流程不受影响。
    """
    now = now or datetime.now()
    base = parse_task(text, now)
    if llm is None or not getattr(llm, "available", False):
        return base

    try:
        raw = llm.parse_task(text, now.strftime("%Y-%m-%d %H:%M"))
    except Exception:
        raw = None

    data = None
    if raw:
        try:
            data = json.loads(_clean_json(raw))
        except (TypeError, ValueError):
            data = None
    if not isinstance(data, dict):
        base.notes.append("AI 解析失败，已使用本地规则")
        return base

    title = str(data.get("title") or "").strip()
    if title:
        base.title = title[:60]

    try:
        duration = int(data.get("duration_min"))
    except (TypeError, ValueError):
        duration = base.duration_min
    base.duration_min = max(5, min(480, duration))

    try:
        priority = int(data.get("priority"))
    except (TypeError, ValueError):
        priority = 0
    if 1 <= priority <= 3:
        base.priority = priority

    deadline = _normalize_deadline(data.get("deadline"), now)
    if deadline:
        base.deadline = deadline
        base.fuzzy = False
        base.needs_clarification = False
        base.question = ""
    elif not base.deadline:
        base.needs_clarification = True
        if not base.question:
            base.question = "这件事希望什么时候前完成？可以告诉我具体日期，比如“明天18点前”。"

    base.source = "llm"
    base.notes.append("由大模型解析")
    return base
