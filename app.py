import json
import re
import sys
import time as _time
import os
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path

import streamlit.components.v1 as components
import pandas as pd
import streamlit as st

from agent.asr import transcribe
from agent.auth import AuthError, AuthManager
from agent.companion import EMPATHY, Companion
from agent.config import (
    EMOTION_LABELS,
    PRIORITY_LABELS,
    STATUS_LABELS,
)
from agent.db import Database
from agent.diary import MOOD_VALENCE, evening_diary, morning_briefing, weekly_review
from agent.emotion import analyze_emotion
from agent.goal import decompose_goal
from agent.llm import LLMClient
from agent.parser import parse_task_ai
from agent.reminders import current_reminder, mark_shown, reminder_times
from agent.safety import SAFETY_DISCLAIMER, check_safety
from agent.scheduler import plan_day, timeline, window_from_memories
from agent.vision import VisionClient

BASE_DIR = Path(__file__).resolve().parent
ICON_FILE = BASE_DIR / "static" / "icon-192.png"
ICON = str(ICON_FILE) if ICON_FILE.exists() else "🧠"

st.set_page_config(page_title="理理", page_icon=ICON, layout="wide")

st.markdown(
    """
    <style>
      /* 顶栏只保留侧边栏按钮，隐藏菜单和工具条 */
      header[data-testid="stHeader"] { background: transparent; }
      [data-testid="stToolbar"] { display: none; }
      [data-testid="stDecoration"] { display: none; }
      #MainMenu { visibility: hidden; }
      footer { visibility: hidden; }
      [data-testid="stSidebarCollapsedControl"] {
          display: flex !important;
          visibility: visible !important;
          width: 2.75rem !important;
          height: 2.75rem !important;
      }
      .block-container {
          padding-top: 0.9rem;
          padding-bottom: 96px;
          padding-left: 1rem;
          padding-right: 1rem;
          max-width: 760px;
      }
      [data-testid="stMetricValue"] { font-size: 1.5rem; }
      .soft-card { border: 1px solid #e6e6e6; border-radius: 14px; padding: 16px 18px; background: #fafafa; }

      /* iOS 上输入框字号小于 16px 会自动放大页面，这里固定为 16px */
      input, textarea, [contenteditable="true"] { font-size: 16px !important; }

      /* 底部导航 */
      .st-key-bottom_nav {
          position: fixed;
          left: 0;
          right: 0;
          bottom: 0;
          z-index: 999;
          background: #ffffff;
          border-top: 1px solid #ececec;
          padding: 4px 6px calc(4px + env(safe-area-inset-bottom));
          box-shadow: 0 -2px 12px rgba(0, 0, 0, 0.04);
      }
      .st-key-bottom_nav [data-testid="stHorizontalBlock"] {
          display: flex;
          width: 100% !important;
          gap: 2px !important;
      }
      .st-key-bottom_nav [data-testid="stColumn"] {
          flex: 1 1 0;
          min-width: 0;
          padding: 0 !important;
      }
      .st-key-bottom_nav [data-testid="stBaseButton-primary"],
      .st-key-bottom_nav [data-testid="stBaseButton-secondary"],
      .st-key-bottom_nav [data-testid="stBaseButton-tertiary"] {
          width: 100% !important;
          min-height: 46px;
          border: none !important;
          border-radius: 10px !important;
          background: transparent !important;
          box-shadow: none !important;
          padding: 4px 0 !important;
          justify-content: center;
      }
      .st-key-bottom_nav button p {
          font-size: 14px;
          line-height: 1.2;
          white-space: nowrap;
          color: #6b6b6b;
          margin: 0;
      }
      .st-key-bottom_nav [data-testid="stBaseButton-primary"] {
          background: #EEF4F2 !important;
      }
      .st-key-bottom_nav [data-testid="stBaseButton-primary"] p {
          color: #2F6F63 !important;
          font-weight: 600;
      }

      /* 对话输入框：抬到底部导航之上，拇指自然够得到 */
      [data-testid="stBottom"] {
          padding-bottom: 64px !important;
          background: transparent;
      }
      [data-testid="stBottomBlockContainer"] {
          padding-bottom: 6px !important;
          padding-top: 0 !important;
      }
      [data-testid="stChatInput"] textarea { font-size: 16px !important; }

      /* 对话页：气泡更紧凑 */
      [data-testid="stChatMessage"] { padding: 0.2rem 0; }
      [data-testid="stChatMessageContent"] p { margin-bottom: 0.2rem; }
      .chat-time { font-size: 11px; color: #9a9a9a; margin-top: 2px; }
    </style>
    """,
    unsafe_allow_html=True,
)

AI_USAGE_TEMPLATE = """一、使用的 AI 工具
工具名称：Trae（DeepSeek-V4.1-Flash）/ 可选 DeepSeek API
使用时间：2026 年 12 月
使用环节：项目骨架、排程算法初稿、情绪词典与朴素贝叶斯基线、界面初稿、测试用例初稿、报告初稿

二、AI 生成内容的范围
1. Python 代码与 Streamlit 界面初稿；
2. 情绪分类的词典与种子语料初稿；
3. 10 条测试用例初稿；
4. 设计说明书初稿与图表建议。

三、本人核验与重构
1. 逐条运行测试，核对实际输出与预期；
2. 对排程冲突、情绪误判、安全转介话术逐项人工检查并修改；
3. 报告中的结论、数据与截图均来自本人实际运行；
4. 对 AI 输出中不准确、不可运行或不符合课程要求的内容进行了删除与重写。

四、未使用 AI 的环节
选题确认、真实使用记录、界面截图、演示视频录制、最终报告定稿与签名。

五、诚信声明
本人已阅读并遵守课程关于 AI 使用的学术诚信规定，知悉未做 AI 使用说明者相应维度记 0 分。"""


@st.cache_resource
def get_auth() -> AuthManager:
    return AuthManager()


@st.cache_resource
def get_user_db(user_id: int, path: str) -> Database:
    db = Database(path)
    return db


GLM_CHAT_URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
DEEPSEEK_CHAT_URL = "https://api.deepseek.com/chat/completions"


def local_key_files() -> list[Path]:
    """可能存着 Key 的文件：随应用附带的体验 Key、本机保存的 Key。"""
    files = []
    if getattr(sys, "frozen", False):
        files.append(Path(sys.executable).resolve().parent / "secret.json")
    files.append(BASE_DIR / "secret.json")
    appdata = os.getenv("APPDATA", "")
    if appdata:
        files.append(Path(appdata) / "Lili" / "key.json")
    return files


def bundled_key() -> str:
    """读安装包自带或本机保存过的 Key；没有就返回空串。"""
    for path in local_key_files():
        try:
            if path.is_file():
                data = json.loads(path.read_text(encoding="utf-8"))
                key = (data.get("zhipu_key") or "").strip()
                if key:
                    return key
        except Exception:
            continue
    return ""


def save_key_locally(key: str) -> bool:
    """把 Key 存到本机 %APPDATA%\\Lili\\key.json，下次打开自动带上。"""
    appdata = os.getenv("APPDATA", "")
    if not appdata:
        return False
    try:
        path = Path(appdata) / "Lili" / "key.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"zhipu_key": key}, ensure_ascii=False), encoding="utf-8")
        return True
    except Exception:
        return False


def server_llm_config() -> tuple[str, str, str, str]:
    """服务端 Key：优先通用变量，其次 DeepSeek，最后智谱（免费额度）。

    返回 (key, base_url, model, 来源说明)。
    """
    key = os.getenv("LLM_API_KEY", "") or os.getenv("DEEPSEEK_API_KEY", "")
    if key:
        return (
            key,
            os.getenv("LLM_BASE_URL", "") or DEEPSEEK_CHAT_URL,
            os.getenv("LLM_MODEL", "") or "deepseek-chat",
            "服务端 DeepSeek",
        )
    glm = (
        os.getenv("ZHIPU_API_KEY", "")
        or os.getenv("GLM_API_KEY", "")
        or os.getenv("BIGMODEL_API_KEY", "")
    ) or bundled_key()
    if glm:
        return (
            glm,
            os.getenv("GLM_BASE_URL", "") or GLM_CHAT_URL,
            os.getenv("GLM_MODEL", "") or "glm-4-flash",
            "服务端 智谱",
        )
    return "", "", "", ""


def reset_chat_state() -> None:
    st.session_state.chat_history = []
    st.session_state.parsed = None
    st.session_state.review_text = ""
    st.session_state.quick_mood_reply = ""


def now_local() -> datetime:
    """优先用浏览器时区（手机真实时间），取不到再退回服务器时间。"""
    try:
        tz_name = st.context.timezone
    except Exception:
        tz_name = None
    if tz_name:
        try:
            return datetime.now(ZoneInfo(tz_name))
        except Exception:
            pass
    return datetime.now()


def do_logout() -> None:
    """退出登录：作废服务端会话，并清掉浏览器里的登录凭据。"""
    token = st.session_state.get("session_token") or read_login_cookie()
    try:
        auth.logout(token)
    except Exception:
        pass
    try:
        clear_login_cookie()
    except Exception:
        pass
    st.session_state.user = None
    st.session_state.session_token = None
    st.session_state.personal_api_key = ""
    st.session_state.glm_key = ""
    st.session_state.vision_key = ""
    reset_chat_state()
    _time.sleep(0.6)
    st.rerun()


THINK_OPEN = chr(60) + "think" + chr(62)
THINK_CLOSE = chr(60) + "/think" + chr(62)


def split_thinking(stream):
    """把模型回复拆成（思考, 正文）。

    智谱 z1 这类模型会把推理写在 THINK_OPEN 与 THINK_CLOSE 之间，
    这里按标签切分；不产出标签的模型只有正文，思考区退回本地判断依据。
    """
    state = "start"
    buf = ""
    for kind, piece in stream:
        if kind == "reasoning":
            yield ("reasoning", piece)
            state = "think"
            continue
        buf += piece
        if state == "start":
            stripped = buf.lstrip()
            if stripped.startswith(THINK_OPEN):
                buf = stripped[len(THINK_OPEN):]
                state = "think"
            elif len(stripped) < len(THINK_OPEN):
                continue
            else:
                state = "answer"
        if state == "think":
            if THINK_CLOSE in buf:
                head, buf = buf.split(THINK_CLOSE, 1)
                if head:
                    yield ("reasoning", head)
                state = "answer"
                if buf:
                    yield ("content", buf)
                    buf = ""
            elif len(buf) > 12:
                yield ("reasoning", buf[:-12])
                buf = buf[-12:]
        else:
            if buf:
                yield ("content", buf)
                buf = ""
    if buf:
        yield ("content" if state == "answer" else "reasoning", buf)


VAGUE_TIME_WORDS = ("有空", "尽快", "过几天", "晚点", "这两天", "改天", "找时间", "抽空", "看情况")


def is_vague_time(text: str) -> bool:
    """时间表达模糊时先追问，避免把猜测写进日程。"""
    if not any(w in text for w in VAGUE_TIME_WORDS):
        return False
    concrete = (
        "点", "小时", "分钟", "今天", "明天", "后天",
        "周一", "周二", "周三", "周四", "周五", "周六", "周日",
    )
    return not any(k in text for k in concrete)


def mood_line(emo) -> str:
    """每条回复末尾都带上这次识别到的心情。"""
    label = EMOTION_LABELS.get(emo.label, emo.label)
    if emo.confidence >= 0.4:
        return f"> 你现在的心情：{label}（置信度 {emo.confidence:.2f}）"
    return (
        f"> 你现在的心情：{label}（置信度 {emo.confidence:.2f}，"
        "把握不大，可在「记录」页纠正）"
    )


def show_text(text: str) -> None:
    st.markdown((text or "").replace("\n", "  \n"))


def today_task_list(tasks: list[dict], plan: dict, day: str) -> list[dict]:
    ids = {a["task_id"] for a in plan.get("assignments", [])}
    items = [t for t in tasks if t["id"] in ids or (t.get("deadline") or "").startswith(day)]
    seen, result = set(), []
    for t in items:
        if t["id"] not in seen:
            seen.add(t["id"])
            result.append(t)
    return result


def add_and_schedule(
    db: Database, parsed, day: str, day_start: str = "07:00", day_end: str = "23:30"
) -> tuple[int, dict]:
    task_id = db.add_task(
        title=parsed.title,
        duration_min=parsed.duration_min,
        deadline=parsed.deadline,
        priority=parsed.priority,
    )
    tasks = db.list_tasks()
    events = db.list_fixed_events(day)
    plan = plan_day(tasks, events, day, day_start=day_start, day_end=day_end)
    for a in plan["assignments"]:
        db.update_task_schedule(a["task_id"], a["start"], a["end"])
    return task_id, plan


def save_plan(db: Database, plan: dict) -> None:
    for a in plan.get("assignments", []):
        db.update_task_schedule(a["task_id"], a["start"], a["end"])


LIFE_HINTS = {
    "吃": "餐饮", "饭": "餐饮", "外卖": "餐饮", "咖啡": "餐饮", "奶茶": "餐饮",
    "买": "开销", "花": "开销", "付": "开销", "元": "开销",
    "见": "社交", "聊": "社交", "约": "社交",
}
TASK_HINTS = ["截止", "提交", "要交", "ddl", "DDL", "作业", "报告", "周报", "开会", "面试", "预约"]

LIFE_CATEGORIES = {
    "wake": "起床",
    "meal": "三餐",
    "sleep": "睡觉",
    "spend": "花费",
    "talk": "关键话",
    "other": "其他",
}

EXTRACT_PROMPT = (
    "从用户这句话里抽取可以记下来的信息，只输出一个 JSON 对象，不要解释。格式："
    '{"tasks":[{"title":"任务名","duration_min":30,"deadline":"YYYY-MM-DD HH:MM","priority":1}],'
    '"records":[{"time":"HH:MM","category":"wake|meal|sleep|spend|talk|other",'
    '"content":"发生了什么","amount":0}]}。'
    "tasks 只在用户明确提到要做、要交、要完成的事时才有；"
    "records 记录已经发生的生活事件（吃了什么、花了多少钱、和谁聊了什么、几点睡）；"
    "纯情绪表达（难受、焦虑、不想说话）和状态描述（作业还堆着、很忙）都不进 records，也不进 tasks；"
    "没有对应内容就返回空数组；不要编造用户没说的信息。今天的日期是 {today}。"
)


IMAGE_REACT_PROMPT = (
    "你是{name}的私人助手理理，刚看完对方发来的截图。下面是读图得到的内容。"
    "请像朋友一样回应：先用一两句复述你从图里看到的关键事实（谁、做了什么、什么时候、花了多少钱），"
    "再说出你察觉到的心情（累、开心、焦虑、被催等，只能依据图里的内容，不能编），"
    "最后给一句很具体、不空泛的回应或建议。"
    "总共 120—220 字，用第二人称“你”，不要用列表，不要复述这段说明，不要提“截图”这个词三次以上。"
)


def extract_with_llm(llm: LLMClient, text: str, day: str) -> dict | None:
    raw = llm.chat(
        [
            # 提示词里含 JSON 花括号，不能用 .format，否则会被当成占位符
            {"role": "system", "content": EXTRACT_PROMPT.replace("{today}", day)},
            {"role": "user", "content": text},
        ],
        temperature=0,
        timeout=20,
    )
    if not raw:
        return None
    cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        data = json.loads(cleaned)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def apply_extraction(db: Database, data: dict, day: str) -> list[str]:
    notes: list[str] = []
    for item in (data.get("tasks") or [])[:5]:
        title = (item.get("title") or "").strip()
        if not title:
            continue
        try:
            duration = int(item.get("duration_min") or 30)
        except (TypeError, ValueError):
            duration = 30
        try:
            priority = int(item.get("priority") or 2)
        except (TypeError, ValueError):
            priority = 2
        db.add_task(
            title=title,
            duration_min=max(5, min(480, duration)),
            deadline=(item.get("deadline") or "").strip(),
            priority=priority if priority in (1, 2, 3) else 2,
        )
        notes.append(f"任务：{title}")
    for item in (data.get("records") or [])[:10]:
        content = (item.get("content") or "").strip()
        if not content:
            continue
        category = item.get("category") or "other"
        if category not in LIFE_CATEGORIES:
            category = "other"
        try:
            amount = float(item.get("amount") or 0) or None
        except (TypeError, ValueError):
            amount = None
        raw_time = (item.get("time") or "").strip()[:5]
        if not re.fullmatch(r"\d{2}:\d{2}", raw_time):
            raw_time = now_local().strftime("%H:%M")
        db.add_life_log(
            day=day,
            time_str=raw_time,
            category=category,
            content=content[:200],
            amount=amount,
        )
        notes.append(f"记录：{content[:24]}")
    return notes


def attachment_dir(user_id: int) -> Path:
    base = Path(os.getenv("MIND_DATA_DIR", "data")) / "attachments" / f"user_{user_id}"
    base.mkdir(parents=True, exist_ok=True)
    return base


def save_attachment(user_id: int, name: str, data: bytes) -> str:
    suffix = Path(name).suffix.lower() or ".jpg"
    target = attachment_dir(user_id) / f"{now_local():%Y%m%d%H%M%S%f}{suffix}"
    target.write_bytes(data)
    return str(target)


def vision_client() -> VisionClient:
    key = st.session_state.get("vision_key", "") or st.session_state.get("glm_key", "")
    if not key:
        key = (
            os.getenv("VISION_API_KEY", "")
            or os.getenv("ZHIPU_API_KEY", "")
            or os.getenv("GLM_API_KEY", "")
            or os.getenv("BIGMODEL_API_KEY", "")
            or bundled_key()
        )
    if not key:
        try:
            key = st.secrets.get("VISION_API_KEY", "")
        except Exception:
            key = ""
    return VisionClient(key or None)


def guess_category(text: str) -> str:
    return next((v for k, v in LIFE_HINTS.items() if k in text), "日常")


def record_life(db: Database, text: str, day: str, content: str | None = None) -> str:
    category = guess_category(text)
    db.add_life_log(
        day=day,
        time_str=now_local().strftime("%H:%M"),
        category=category,
        content=(content or text)[:200],
    )
    return category


def auto_record_from_text(db: Database, text: str, day: str, llm: LLMClient) -> list[str]:
    """把从截图里读到的内容记成生活流水/任务，只做保守判断。"""
    notes: list[str] = []
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    if not lines:
        return notes
    content = "；".join(lines[:6])[:200]
    category = record_life(db, text, day, content)
    notes.append(f"生活流水（{category}）：{content[:40]}…")
    if any(h in text for h in TASK_HINTS):
        parsed = parse_task_ai(content, llm)
        if parsed and parsed.title:
            db.add_task(
                title=parsed.title,
                duration_min=parsed.duration_min,
                deadline=parsed.deadline,
                priority=parsed.priority,
            )
            notes.append(f"任务：{parsed.title}")
    return notes


def chat_messages(db: Database, text: str, day: str, name: str, mood_now: str = "") -> list[dict]:
    tasks = db.list_tasks()
    pending = [t for t in tasks if t["status"] == "pending"]
    task_lines = []
    for t in pending[:6]:
        due = f"，截止 {t['deadline'][5:16]}" if t.get("deadline") else ""
        task_lines.append(f"- {t['title']}（{t['duration_min']} 分钟{due}）")
    logs = db.list_life_logs(day)[-6:]
    log_lines = [
        f"- {x['time']} {LIFE_CATEGORIES.get(x['category'], x['category'])}：{x['content']}"
        + (f"（{x['amount']:.0f} 元）" if x.get("amount") else "")
        for x in logs
    ]
    moods = db.list_moods(day)
    mood_hint = EMOTION_LABELS.get(moods[-1]["label"], "") if moods else ""
    mem = db.all_memories()
    facts = []
    for k, label in [
        ("sleep_start", "通常睡"),
        ("sleep_end", "通常起"),
        ("preferred_focus_time", "高效时段"),
        ("avoid", "要避开"),
        ("encouragement_style", "沟通偏好"),
    ]:
        if mem.get(k):
            facts.append(f"{label}{mem[k]}")
    weekday = "一二三四五六日"[date.fromisoformat(day).weekday()]

    system = (
        f"你是「理理」，陪{name}把日子理清楚的小助手。今天是 {day}（周{weekday}）。"
        "你说话像一个靠谱的朋友：自然、具体、不说教，也不打官腔。\n\n"
        "你手上掌握的实况（只依据这些和对方刚说的话）：\n"
        f"待办 {len(pending)} 件：\n" + ("\n".join(task_lines) if task_lines else "（暂无）") + "\n"
        "今天已经记下的事：\n" + ("\n".join(log_lines) if log_lines else "（暂无）") + "\n"
        + (f"最近情绪：{mood_hint}\n" if mood_hint else "")
        + (f"这句话的情绪识别：{mood_now}（置信度低时可忽略）\n" if mood_now else "")
        + (f"个人习惯：{'；'.join(facts)}\n" if facts else "")
        + "\n回答要求：\n"
        "1. 先接住对方说的内容，一两句就够，别套模板，也别每句都反问；\n"
        "2. 对方问计划、时间、花销、情绪时，结合上面的真实记录回答，能点名具体任务和时间；\n"
        "3. 一般 100—250 字；问题复杂可以写到 400 字；只有对方明确要清单或用例才分条；\n"
        "4. 不要编造没发生的任务、金额、时间和对方没说过的事；没记录就说没记录；\n"
        "5. 不做心理诊断，不给医学结论；只在对方明确表达危险时才提示求助专业帮助；\n"
        "6. 不要以“作为一个 AI”开头，不要复述对方原话。"
    )
    messages = [{"role": "system", "content": system}]
    for m in db.list_chat(limit=12):
        if m["role"] in ("user", "assistant"):
            messages.append({"role": m["role"], "content": m["content"]})
    return messages


def after_chat_side_effects(db: Database, text: str, day: str, llm: LLMClient) -> list[str]:
    """对话之外顺手把情绪、任务、流水记下来，返回记了什么。"""
    emotion = analyze_emotion(text)
    db.add_mood(
        day=day,
        time_str=now_local().strftime("%H:%M"),
        text=text,
        label=emotion.label,
        confidence=emotion.confidence,
        source="chat",
    )
    notes: list[str] = []
    if llm.available:
        data = extract_with_llm(llm, text, day)
        if data:
            notes = apply_extraction(db, data, day)
    if not notes:
        if any(h in text for h in TASK_HINTS):
            parsed = parse_task_ai(text, llm)
            if parsed and parsed.title and parsed.deadline:
                db.add_task(
                    title=parsed.title,
                    duration_min=parsed.duration_min,
                    deadline=parsed.deadline,
                    priority=parsed.priority,
                )
                notes.append(f"任务：{parsed.title}")
        if any(k in text for k in LIFE_HINTS):
            category = record_life(db, text, day)
            notes.append(f"生活流水（{category}）")
    return notes


auth = get_auth()

COOKIE_NAME = "lili_token"
COOKIE_DAYS = 30


def read_login_cookie() -> str:
    """从浏览器随请求带上的 Cookie 里取登录凭据。"""
    try:
        return (st.context.cookies or {}).get(COOKIE_NAME, "") or ""
    except Exception:
        return ""


def write_login_cookie(token: str) -> None:
    js = (
        f"document.cookie='{COOKIE_NAME}={token}; path=/; "
        f"max-age={COOKIE_DAYS * 24 * 3600}; SameSite=Lax';"
    )
    components.html(
        "<script>try{window.parent." + js + "}catch(e){document." + js + "}</script>",
        height=0,
    )


def clear_login_cookie() -> None:
    js = f"document.cookie='{COOKIE_NAME}=; path=/; max-age=0';"
    components.html(
        "<script>try{window.parent." + js + "}catch(e){document." + js + "}</script>",
        height=0,
    )

for key, value in {
    "chat_history": [],
    "parsed": None,
    "review_text": "",
    "quick_mood_reply": "",
    "user": None,
    "session_token": None,
    "personal_api_key": "",
    "glm_key": "",
    "cookie_checked": False,
}.items():
    if key not in st.session_state:
        st.session_state[key] = value

# ---------- 登录态 ----------
if st.session_state.user is None and st.session_state.session_token:
    cached = auth.get_user_by_token(st.session_state.session_token)
    if cached:
        st.session_state.user = cached
    else:
        st.session_state.session_token = None

if st.session_state.user is None:
    cookie_token = read_login_cookie()
    if cookie_token:
        cached = auth.get_user_by_token(cookie_token)
        if cached:
            st.session_state.user = cached
            st.session_state.session_token = cookie_token
            st.rerun()

if st.session_state.user is None:
    st.title("理理")
    st.caption("理清思路，安安心心。一人一个账号，每个账号独立数据库。没有账号可以先注册。")

    login_tab, register_tab = st.tabs(["登录", "注册"])
    with login_tab:
        with st.form("login_form"):
            login_username = st.text_input("用户名")
            login_password = st.text_input("密码", type="password")
            login_submit = st.form_submit_button("登录")
        if login_submit:
            try:
                user, token = auth.login(login_username, login_password)
                st.session_state.user = user
                st.session_state.session_token = token
                write_login_cookie(token)
                reset_chat_state()
                _time.sleep(0.6)
                st.rerun()
            except AuthError as exc:
                st.error(str(exc))

    with register_tab:
        with st.form("register_form"):
            reg_username = st.text_input("用户名（2-20 位中文/字母/数字/下划线）")
            reg_display = st.text_input("怎么称呼你")
            reg_password = st.text_input("密码（至少 8 位）", type="password")
            reg_confirm = st.text_input("确认密码", type="password")
            reg_submit = st.form_submit_button("创建账号")
        if reg_submit:
            if reg_password != reg_confirm:
                st.error("两次输入的密码不一致。")
            else:
                try:
                    auth.register(reg_username, reg_password, reg_display)
                    user, token = auth.login(reg_username, reg_password)
                    st.session_state.user = user
                    st.session_state.session_token = token
                    write_login_cookie(token)
                    reset_chat_state()
                    _time.sleep(0.6)
                    st.rerun()
                except AuthError as exc:
                    st.error(str(exc))

    st.divider()
    st.caption(
        "隐私说明：每个账号使用独立数据库，数据默认只保存在本机；"
        "公开部署时请使用匿名账号，不要在对话或生活流水中填写真实姓名、住址、身份证号等敏感信息。"
    )
    st.stop()

user = st.session_state.user
db = get_user_db(user["id"], str(auth.db_path_for(user)))

# ---------------- 侧边栏 ----------------
st.sidebar.title("理理")
st.sidebar.caption("理清思路，安安心心 · 课程作品")
st.sidebar.caption(f"账号：{user['username']} · {user['display_name']}")
selected_date = st.sidebar.date_input("查看日期", value=now_local().date())
selected_date = selected_date or now_local().date()
day = selected_date.isoformat()

name = user["display_name"]
env_key, env_base, env_model, env_source = server_llm_config()
personal_key = st.session_state.get("personal_api_key", "")
personal_base = st.session_state.get("personal_api_base", "")
personal_model = st.session_state.get("personal_model", "")
session_glm = st.session_state.get("glm_key", "")
if personal_key:
    llm = LLMClient(
        personal_key,
        model=personal_model or None,
        base_url=personal_base or None,
    )
    source = "个人 Key"
elif session_glm:
    llm = LLMClient(
        session_glm,
        model=personal_model or (env_model if env_source.endswith("智谱") else "") or "glm-4-flash",
        base_url=GLM_CHAT_URL,
    )
    source = "智谱 Key"
elif env_key:
    llm = LLMClient(env_key, model=env_model, base_url=env_base)
    source = env_source
else:
    llm = LLMClient(None)
    source = ""
# 默认用快模型保证响应速度；想看到模型自己的推理，把环境变量 LILI_THINK 设为 1，
# 就会改用会写思考过程的模型（智谱 z1 / DeepSeek reasoner），速度会慢一些。
think_llm = None
if llm.available and os.getenv("LILI_THINK", "") == "1":
    if "bigmodel" in (llm.base_url or ""):
        think_llm = LLMClient(llm.api_key, model="glm-z1-flash", base_url=llm.base_url)
    elif "deepseek" in (llm.base_url or ""):
        think_llm = LLMClient(llm.api_key, model="deepseek-reasoner", base_url=llm.base_url)

if llm.available:
    tip = f" · 思考模型 {think_llm.model}" if think_llm else ""
    st.sidebar.success(f"对话模型已连接（{source or '已配置'}）{tip}")
else:
    st.sidebar.info("离线模式：规则回复 + 本地情绪分类，数据不出本机")

st.sidebar.divider()
with st.sidebar.expander("清空我的数据"):
    st.caption("删除任务、流水、情绪、日记和对话，账号保留，不能撤销。")
    if st.button("确认清空", key="wipe_my_data"):
        db.clear_all()
        reset_chat_state()
        st.rerun()
if st.sidebar.button("退出登录"):
    do_logout()
st.sidebar.caption(
    "隐私：每个账号独立数据库 data/users/user_<id>.db；"
    "API 模式下对话文本会发送给模型服务商。"
)

# ---------------- 数据 ----------------
tasks = db.list_tasks()
events = db.list_fixed_events(day)
moods_today = db.list_moods(day)
checkins_today = db.list_checkins(day)
memories = db.all_memories()
commitments = db.list_commitments()
window_start, window_end = window_from_memories(memories)
plan = plan_day(tasks, events, day, day_start=window_start, day_end=window_end)
today_tasks = today_task_list(tasks, plan, day)
done_today = sum(1 for t in today_tasks if t["status"] == "done")
completion = (done_today / len(today_tasks)) if today_tasks else 0.0

st.title("理理")

PAGES = ["对话", "今日", "任务", "记录", "我的"]


def set_page(label: str) -> None:
    st.session_state.page = label


if "page" not in st.session_state:
    st.session_state.page = "对话"

nav_box = st.container(key="bottom_nav")
with nav_box:
    nav_cols = st.columns(len(PAGES), gap="small")
    for col, label in zip(nav_cols, PAGES):
        col.button(
            label,
            key=f"nav_{label}",
            use_container_width=True,
            type="primary" if st.session_state.page == label else "tertiary",
            on_click=set_page,
            args=(label,),
        )
page = st.session_state.page

# ---------------- 对话 ----------------
if page == "对话":
    st.caption("直接说话，或者发截图。截图里的时间、花费和要做的事，我会自动记到对应页面。")
    if not llm.available:
        st.warning(
            "现在没接上大模型，用的是离线规则回复，所以会显得笨。"
            "去「我的」→「智谱 Key」填一个 glm-4-flash 的 Key（免费额度够用），"
            "就能像正常 AI 一样对话；填好后本次使用期间一直有效。"
        )

    history = db.list_chat(limit=80)
    if not history:
        st.info(
            "还没有对话。可以说“今天上午上课，下午写作业”，"
            "也可以发一张聊天截图，我来读里面的信息。"
        )

    for msg in history:
        avatar = "🧑" if msg["role"] == "user" else ICON
        with st.chat_message(msg["role"], avatar=avatar):
            if msg.get("image"):
                for raw_path in str(msg["image"]).split("|"):
                    img_path = Path(raw_path)
                    if raw_path and img_path.exists():
                        st.image(str(img_path), width=200)
            if msg.get("reasoning"):
                with st.expander("思考过程", expanded=False):
                    st.markdown(msg["reasoning"])
            if msg.get("content"):
                st.markdown(msg["content"])
            st.markdown(f'<div class="chat-time">{msg["ts"]}</div>', unsafe_allow_html=True)

    submitted = st.chat_input(
        "和理理说点什么",
        accept_file="multiple",
        file_type=["png", "jpg", "jpeg", "webp"],
        max_upload_size=10,
        accept_audio=True,
    )
    if submitted:
        text = (submitted.text or "").strip()
        files = list(submitted.files or [])
        voice_text = ""
        voice_audio = getattr(submitted, "audio", None)
        if voice_audio:
            raw = voice_audio.getvalue() if hasattr(voice_audio, "getvalue") else voice_audio
            voice_text, asr_error = transcribe(raw, llm.api_key)
            if asr_error:
                st.warning(asr_error)
            else:
                text = f"{text} {voice_text}".strip()
                st.caption(f"🎤 语音转成文字：{voice_text}")
        pending = st.session_state.get("pending_clarify", "")
        if text and not pending and is_vague_time(text):
            st.session_state.pending_clarify = text
            db.add_chat("user", text, day)
            ask = (
                "这句话里的时间还不够具体，我先不动你的日程。"
                "你希望 **几点前** 做完？大概需要多久？"
                "比如回我“明天 18 点前，30 分钟”，我立刻排进去。"
            )
            db.add_chat("assistant", ask, day)
            _time.sleep(0.2)
            st.rerun()
        if pending:
            text = f"{pending}（补充时间：{text}）"
            st.session_state.pending_clarify = ""
        if text or files:
            img_paths: list[str] = []
            extracted: list[str] = []
            vc = vision_client()
            for f in files:
                data = f.getvalue() if hasattr(f, "getvalue") else f.read()
                img_paths.append(save_attachment(user["id"], f.name, data))
                if vc.available:
                    desc = vc.describe(data, mime=f.type or "image/jpeg")
                    if desc:
                        extracted.append(desc)
            db.add_chat(
                "user",
                (f"🎤 {text}" if voice_text else text) or f"（发了 {len(img_paths)} 张图片）",
                day,
                image="|".join(img_paths),
            )

            reply_parts: list[str] = []
            thinking_text = ""
            if extracted:
                joined = "\n".join(extracted)
                notes: list[str] = []
                data = extract_with_llm(llm, joined, day) if llm.available else None
                if data:
                    # 读图得到的是结构化描述，只留短的、具体的事实，避免整段描述被当成流水
                    clean = []
                    for item in data.get("records") or []:
                        content = (item.get("content") or "").strip()
                        if content and "【" not in content and len(content) <= 60:
                            clean.append(item)
                    data["records"] = clean
                    notes = apply_extraction(db, data, day)
                else:
                    notes = auto_record_from_text(db, joined, day, llm)
                reaction = ""
                if llm.available:
                    reaction = (
                        llm.chat(
                            [
                                {"role": "system", "content": IMAGE_REACT_PROMPT.format(name=name)},
                                {"role": "user", "content": joined[:2000]},
                            ],
                            temperature=0.7,
                            timeout=60,
                        )
                        or ""
                    )
                if reaction.strip():
                    reply_parts.append(reaction.strip())
                else:
                    preview = joined[:300] + ("…" if len(joined) > 300 else "")
                    reply_parts.append(f"我从图里读到：\n\n{preview}")
                if notes:
                    reply_parts.append("已经记好：\n" + "\n".join(f"- {n}" for n in notes))
                reply_parts.append(mood_line(analyze_emotion(joined)))
            elif files:
                reply_parts.append(
                    "图片我收到了，但还没配置图片识别。"
                    "去「我的 → 设置」里填一个智谱 GLM-4V 的 Key，我就能读图里的内容。"
                )

            if text:
                emo = analyze_emotion(text)
                emo_label = EMOTION_LABELS.get(emo.label, emo.label)
                if llm.available:
                    with st.chat_message("user", avatar="🧑"):
                        st.markdown(f"🎤 {text}" if voice_text else text)
                    trace = [
                        f"今天的待办 {len(today_tasks)} 项（已完成 {done_today} 项），"
                        f"生活流水 {len(db.list_life_logs(day))} 条。",
                        (
                            f"情绪识别：{emo_label}（置信度 {emo.confidence:.2f}）"
                            if emo.confidence >= 0.4
                            else f"情绪识别：{emo_label}（置信度 {emo.confidence:.2f}，把握不大）"
                        ),
                        f"回复模型：{llm.model}",
                    ]
                    with st.chat_message("assistant", avatar=ICON):
                        status = st.status("理理正在想…", expanded=True)
                        think_ph = status.empty()
                        think_ph.markdown("\n\n".join(trace))
                        holder = st.empty()
                        acc = ""
                        reasoning = ""
                        msgs = chat_messages(
                            db,
                            text,
                            day,
                            name,
                            emo_label if emo.confidence >= 0.4 else "",
                        )

                        def streams_with_fallback():
                            """先试会思考的模型，它什么都没产出就退回普通模型。"""
                            if think_llm is not None:
                                msgs_think = msgs + [
                                    {
                                        "role": "system",
                                        "content": (
                                            f"请先在 {THINK_OPEN} 与 {THINK_CLOSE} 之间写下你的判断过程"
                                            "（不超过 200 字，说清你看到的情绪、要参考的记录、打算怎么回应），"
                                            "再在标签外用正文回答，正文里不要重复思考内容。"
                                        ),
                                    }
                                ]
                                produced = False
                                for item in split_thinking(think_llm.chat_stream(msgs_think)):
                                    produced = True
                                    yield item
                                if produced:
                                    return
                            yield from split_thinking(llm.chat_stream(msgs))

                        for kind, piece in streams_with_fallback():
                            if kind == "reasoning":
                                reasoning += piece
                                think_ph.markdown(reasoning)
                                continue
                            if not acc and reasoning:
                                status.update(label="想好了，正在回复", state="running")
                            acc += piece
                            holder.markdown(acc)
                        if reasoning.strip():
                            status.update(label="已想好（点开看思考过程）", state="complete", expanded=False)
                            thinking_text = reasoning.strip()
                        else:
                            status.update(label="刚才的判断依据（点开看）", state="complete", expanded=False)
                            thinking_text = "\n".join(trace)
                    if acc.strip():
                        reply_parts.append(acc.strip())
                        reply_parts.append(mood_line(emo))
                        notes = after_chat_side_effects(db, text, day, llm)
                        if notes:
                            reply_parts.append("已记下：" + "、".join(notes[:6]))
                            thinking_text += "\n\n这条消息记下了：" + "、".join(notes[:6])
                    else:
                        result = Companion(db, llm).respond(text, day, name)
                        reply_parts.append(result["text"])
                        reply_parts.append(mood_line(emo))
                else:
                    result = Companion(db, llm).respond(text, day, name)
                    reply_parts.append(result["text"])
                    reply_parts.append(mood_line(emo))
                    if result["type"] in ("emotion", "chat", "task_added", "checkin"):
                        if any(k in text for k in LIFE_HINTS):
                            category = record_life(db, text, day)
                            reply_parts.append(f"顺手记进生活流水了（{category}）。")
            elif not files:
                reply_parts.append("我在。你可以直接说今天发生了什么，或者发一张截图。")

            db.add_chat("assistant", "\n\n".join(reply_parts), day, reasoning=thinking_text)
            st.rerun()

# ---------------- 今日 ----------------
if page == "今日":
    if selected_date == date.today():
        reminder = current_reminder(now_local(), memories)
        if reminder:
            with st.container(border=True):
                rcol1, rcol2 = st.columns([5, 1])
                rcol1.info(f"站内提醒 · {reminder['time']}\n\n{reminder['text']}")
                if rcol2.button("知道了", key=f"ack_{reminder['key']}"):
                    mark_shown(db, reminder)
                    st.rerun()

    st.caption("想聊天或发截图，去底部的「对话」。")

    has_any = bool(tasks) or bool(events) or bool(moods_today) or bool(db.list_life_logs(day))

    # 首次使用引导：全新账号还没有任何数据时，给一次上手说明，点过就不再出现
    if (
        not st.session_state.get("welcome_done")
        and not has_any
        and not db.list_chat(limit=1)
    ):
        with st.container(border=True):
            st.markdown("#### 欢迎使用理理")
            st.markdown("理清思路，安安心心。三步就能上手：")
            st.markdown(
                "**第 1 步 · 说一句**　去底部「对话」说今天要做的事，"
                "比如「明天上午十点前交周报」；也可以点输入框右边的麦克风直接说。\n\n"
                "**第 2 步 · 我替你整理**　自动拆成任务、生活流水和心情，排进下面的时间线，"
                "你不用填表。\n\n"
                "**第 3 步 · 随时回看**　「任务」看进度，「记录」看近一周的流水、情绪和花销。"
            )
            if st.button("开始使用", key="welcome_start", type="primary"):
                st.session_state.welcome_done = True
                st.rerun()

    left, right = st.columns([2, 1])
    with left:
        st.subheader(f"{selected_date} · 今日简报")
        if not has_any:
            st.info(
                "今天还没有任何记录。去「对话」说一句今天要做的事或发生的事，"
                "这里才会出现简报；我不会凭空替你编。"
            )
        else:
            briefing = morning_briefing(
                day, tasks, plan, moods_today, memories, commitments, name
            )
            with st.container(border=True):
                show_text(briefing)
    with right:
        st.subheader("今天的状态")
        c1, c2 = st.columns(2)
        c1.metric("今日任务", len(today_tasks))
        c2.metric("已完成", done_today)
        c3, c4 = st.columns(2)
        c3.metric("完成率", f"{completion:.0%}")
        mood_label = EMOTION_LABELS.get(moods_today[-1]["label"], "未记录") if moods_today else "未记录"
        c4.metric("最近心情", mood_label)
        st.caption("情绪分类是概率判断，不是心理诊断。")

    st.divider()
    st.subheader("快捷记生活流水")
    with st.container(border=True):
        qnow = now_local().strftime("%H:%M")
        st.caption(f"一键记下当前时间（{qnow}），记录到 {day}；详细内容可以到“生活流水”页补。")
        q1, q2, q3 = st.columns(3)
        if q1.button("起床了", key="quick_wake"):
            db.add_life_log(day, qnow, "wake", f"{qnow} 起床")
            st.rerun()
        if q2.button("吃饭了", key="quick_meal"):
            db.add_life_log(day, qnow, "meal", "吃饭")
            st.rerun()
        if q3.button("准备睡了", key="quick_sleep"):
            db.add_life_log(day, qnow, "sleep", f"{qnow} 准备睡觉")
            st.rerun()
        with st.form("quick_spend_form", clear_on_submit=True):
            s1, s2, s3 = st.columns([3, 1, 1])
            spend_note = s1.text_input(
                "花费说明", placeholder="例：午饭牛肉面", label_visibility="collapsed"
            )
            spend_amount = s2.number_input(
                "金额", min_value=0.0, step=1.0, format="%.2f", label_visibility="collapsed"
            )
            spend_submit = s3.form_submit_button("记花费")
            if spend_submit:
                if spend_amount <= 0:
                    st.error("金额需要大于 0。")
                else:
                    db.add_life_log(
                        day,
                        qnow,
                        "spend",
                        spend_note.strip() or "花费",
                        spend_amount,
                    )
                    st.rerun()

    st.divider()
    st.subheader("补记一笔")
    with st.form("life_log_form", clear_on_submit=True):
        lcol1, lcol2 = st.columns(2)
        life_category = lcol1.selectbox(
            "类别",
            options=list(LIFE_CATEGORIES.keys()),
            format_func=lambda k: LIFE_CATEGORIES[k],
            key="life_category",
        )
        life_time = lcol2.time_input(
            "时间",
            value=now_local().time().replace(second=0, microsecond=0),
            key="life_time",
        )
        life_content = st.text_input(
            "内容",
            placeholder="例：午饭吃了牛肉面 / 和室友聊了实习",
            key="life_content",
        )
        life_amount = st.number_input(
            "金额（元，只有花费需要填）",
            min_value=0.0,
            step=1.0,
            format="%.2f",
            key="life_amount",
        )
        with st.expander("补充细节（可选）"):
            life_location = st.text_input("地点", placeholder="例：食堂、图书馆", key="life_location")
            life_person = st.text_input("人物", placeholder="例：室友、一个人", key="life_person")
        life_submit = st.form_submit_button("记一笔")
    if life_submit:
        if not life_content.strip():
            st.error("内容不能为空。")
        else:
            db.add_life_log(
                day,
                life_time.strftime("%H:%M"),
                life_category,
                life_content.strip(),
                life_amount if life_amount > 0 else None,
                location=life_location.strip(),
                person=life_person.strip(),
            )
            st.rerun()

    st.markdown("**今天记下的**")
    today_logs = db.list_life_logs(day)
    if not today_logs:
        st.info("今天还没有记录。可以直接在上面补一笔，或者在「对话」里说一句。")
    for log_item in today_logs:
        cols = st.columns([1, 1.2, 3.6, 0.8])
        cols[0].caption(log_item["time"])
        cols[1].markdown(LIFE_CATEGORIES.get(log_item["category"], log_item["category"]))
        cols[2].markdown(log_item["content"])
        if cols[3].button("删", key=f"life_del_{log_item['id']}"):
            db.delete_life_log(log_item["id"])
            st.rerun()

    st.divider()
    st.subheader("今日时间线")
    rows = timeline(plan, events)
    if not rows:
        st.info("今天还没有固定日程或已排入的任务。可以在“任务与日程”里生成日程。")
    for row in rows:
        with st.container(border=True):
            cols = st.columns([1.2, 4, 1.2])
            cols[0].markdown(f"**{row['start'][11:]}–{row['end'][11:]}**")
            loc = f" · {row['location']}" if row.get("location") else ""
            cols[1].markdown(f"**{row['title']}**  \n{row['kind']}{loc}")
            if row["kind"] == "任务":
                task = next((t for t in tasks if t["id"] == row["task_id"]), None)
                if task and task["status"] == "done":
                    cols[2].success("已完成")
                else:
                    if cols[2].button("标记完成", key=f"today_done_{row['task_id']}_{day}"):
                        db.update_task_status(row["task_id"], "done")
                        db.add_checkin(row["task_id"], day, "done", note="今日页快捷打卡")
                        st.rerun()

    st.divider()
    st.subheader("快速记一件事")
    quick = st.text_area(
        "用一句话说，我来解析时间、时长和优先级",
        placeholder="例：下周三前把报销材料准备好，大概1小时，重要",
        key="quick_text",
    )
    qcol1, qcol2 = st.columns([1, 1])
    if qcol1.button("解析这句话", key="quick_parse"):
        st.session_state.parsed = parse_task_ai(quick, llm)
    if st.session_state.parsed:
        p = st.session_state.parsed
        st.info(
            f"任务：{p.title}｜时长：{p.duration_min} 分钟｜"
            f"截止：{p.deadline or '待确认'}｜优先级：{PRIORITY_LABELS[p.priority]}"
        )
        st.caption(
            "解析方式：大模型（AI）"
            if p.source == "llm"
            else "解析方式：本地规则（未配置模型或模型调用失败，主线仍可用）"
        )
        if p.needs_clarification:
            st.warning(p.question)
        if qcol2.button("确认添加", key="quick_confirm"):
            if p.needs_clarification and not p.deadline:
                st.error("请先补充一个明确的截止时间，再添加。可以改写为“明天18点前……”")
            else:
                _, new_plan = add_and_schedule(db, p, day, window_start, window_end)
                st.session_state.parsed = None
                st.success(f"已加入：“{p.title}”")
                st.rerun()

    st.divider()
    st.subheader("现在的心情")
    quick_mood = st.text_input("一句话记录，例如：有点焦虑，但还能撑住", key="quick_mood_text")
    if st.button("记录并回应", key="quick_mood_btn") and quick_mood.strip():
        result = analyze_emotion(quick_mood)
        db.add_mood(day, now_local().strftime("%H:%M"), quick_mood, result.label, result.confidence, "quick")
        safety = check_safety(quick_mood)
        if safety.level != "none":
            st.error(safety.message)
        else:
            st.success(f"识别为：{result.label_zh}（置信度 {result.confidence:.2f}）")
            st.write(EMPATHY.get(result.label, EMPATHY["neutral"]))

if page == "记录":
    st.subheader("记录")
    st.caption("按时间段回看记下的生活流水。补记在「今日」页，聊天里说过的事会自动记到这里。")

    RANGE_OPTIONS = {"近一周": 7, "近一月": 30, "近三月": 90, "近半年": 180}
    picked = st.segmented_control(
        "时间段",
        options=list(RANGE_OPTIONS.keys()),
        default="近一周",
        key="log_range",
        label_visibility="collapsed",
        width="stretch",
    )
    picked = picked or "近一周"
    span_days = RANGE_OPTIONS[picked]
    logs = db.list_life_logs(days=span_days)

    if not logs:
        st.info(f"{picked}还没有记录。")
    else:
        total_spend = sum(float(x["amount"] or 0) for x in logs)
        active_days = len({x["date"] for x in logs})
        c1, c2, c3 = st.columns(3)
        c1.metric("记录条数", len(logs))
        c2.metric("有记录天数", active_days)
        c3.metric("花费合计", f"¥{total_spend:.0f}")

        table = pd.DataFrame(
            [
                {
                    "日期": x["date"],
                    "时间": x["time"],
                    "类别": LIFE_CATEGORIES.get(x["category"], x["category"]),
                    "内容": x["content"],
                    "金额": f"{float(x['amount']):.0f}" if x["amount"] else "",
                    "地点": x.get("location") or "",
                    "人物": x.get("person") or "",
                }
                for x in logs
            ]
        )
        st.dataframe(table, hide_index=True)

        spend_rows = [
            {"日期": x["date"], "金额": float(x["amount"] or 0)}
            for x in logs
            if float(x["amount"] or 0) > 0
        ]
        if spend_rows:
            st.markdown("**花费趋势**")
            sdf = pd.DataFrame(spend_rows).groupby("日期", as_index=False)["金额"].sum()
            st.bar_chart(sdf.set_index("日期")["金额"])
            st.caption(f"{picked}合计：¥{sdf['金额'].sum():.2f}")

# ---------------- 任务与日程 ----------------
if page == "任务":
    st.subheader("任务与日程")
    st.caption("排程规则：固定日程 + 睡眠边界 + 截止时间 + 优先级；先排高优先级和临近截止的任务，再填零碎空档。")

    with st.expander("AI 目标拆解：把长期目标拆成每天能做的任务", expanded=False):
        st.caption("模型会拆出里程碑和 4–10 个任务；未配置模型或调用失败时，自动退回规则模板，仍然可用。")
        goal_text = st.text_area(
            "目标",
            placeholder="例如：两周内完成课程论文初稿",
            key="goal_text",
        )
        gc1, gc2 = st.columns(2)
        with gc1:
            goal_deadline = st.date_input(
                "目标截止日期",
                value=selected_date + timedelta(days=7),
                key="goal_deadline",
            )
        with gc2:
            goal_daily = st.number_input(
                "每天可投入（分钟）",
                min_value=15,
                max_value=480,
                value=90,
                step=15,
                key="goal_daily",
            )
        if st.button("AI 拆解目标", key="goal_decompose_btn"):
            if not goal_text.strip():
                st.error("先写一个目标，再拆解。")
            else:
                goal_plan = decompose_goal(
                    goal_text, goal_deadline, int(goal_daily), llm, today=selected_date
                )
                st.session_state["goal_plan"] = goal_plan
                if goal_plan.source == "llm":
                    st.success("已用模型拆解。先检查任务，再决定是否加入任务库。")
                else:
                    st.warning(goal_plan.note)
        goal_plan = st.session_state.get("goal_plan")
        if goal_plan:
            st.markdown("**里程碑**")
            for m in goal_plan.milestones:
                st.write(f"- {m}")
            st.markdown("**任务预览**")
            preview = pd.DataFrame([
                {
                    "任务": t["title"],
                    "时长(分钟)": t["duration_min"],
                    "截止": t["deadline"],
                    "优先级": PRIORITY_LABELS.get(t["priority"], "中"),
                    "分类": t.get("category", ""),
                }
                for t in goal_plan.tasks
            ])
            st.table(preview)
            if st.button("全部加入任务库", key="goal_add_btn"):
                for t in goal_plan.tasks:
                    db.add_task(
                        t["title"],
                        int(t["duration_min"]),
                        t["deadline"],
                        int(t["priority"]),
                        t.get("category", "目标拆解"),
                    )
                count = len(goal_plan.tasks)
                st.session_state["goal_plan"] = None
                st.success(f"已加入 {count} 个任务，可以继续生成今日日程。")
                st.rerun()

    col_a, col_b = st.columns([2, 1])
    with col_a:
        st.markdown("**手动添加**")
        with st.form("manual_task_form"):
            title = st.text_input("任务名称")
            duration = st.number_input("预计时长（分钟）", min_value=5, max_value=480, value=30, step=5)
            d_date = st.date_input("截止日期", value=selected_date, key="manual_date")
            d_time = st.time_input("截止时间", value=time(23, 59), key="manual_time")
            priority = st.selectbox(
                "优先级", options=[3, 2, 1], format_func=lambda x: PRIORITY_LABELS[x]
            )
            submitted = st.form_submit_button("添加任务")
            if submitted:
                if not title.strip():
                    st.error("任务名称不能为空。")
                else:
                    deadline = datetime.combine(d_date, d_time).strftime("%Y-%m-%d %H:%M")
                    db.add_task(title.strip(), int(duration), deadline, int(priority))
                    new_plan = plan_day(
                        db.list_tasks(),
                        db.list_fixed_events(day),
                        day,
                        day_start=window_start,
                        day_end=window_end,
                    )
                    save_plan(db, new_plan)
                    st.success("已添加并重新排程。")
                    st.rerun()
    with col_b:
        st.markdown("**操作**")
        if st.button("生成 / 重排今日日程", key="plan_btn"):
            new_plan = plan_day(
                db.list_tasks(),
                db.list_fixed_events(day),
                day,
                day_start=window_start,
                day_end=window_end,
            )
            save_plan(db, new_plan)
            st.rerun()
        st.caption("重排只移动未完成任务，固定日程不会被覆盖。")

    active_plan = plan
    if active_plan.get("conflicts"):
        for c in active_plan["conflicts"]:
            st.warning(c["message"])

    st.markdown("**已排入**")
    if not active_plan.get("assignments"):
        st.info("还没有排入任何任务。点“生成 / 重排今日日程”。")
    for a in active_plan.get("assignments", []):
        task = next((t for t in tasks if t["id"] == a["task_id"]), None)
        with st.container(border=True):
            cols = st.columns([1.1, 4, 1, 1])
            cols[0].markdown(f"**{a['start'][11:]}–{a['end'][11:]}**")
            cols[1].markdown(
                f"**{a['title']}**  \n优先级：{PRIORITY_LABELS.get(a['priority'], '中')}｜预计 {a['duration_min']} 分钟"
            )
            if task and task["status"] == "done":
                cols[2].success("已完成")
            else:
                if cols[2].button("完成", key=f"plan_done_{a['task_id']}"):
                    db.update_task_status(a["task_id"], "done")
                    db.add_checkin(a["task_id"], day, "done", note="任务页打卡")
                    st.rerun()
                if cols[3].button("删除", key=f"plan_del_{a['task_id']}"):
                    db.delete_task(a["task_id"])
                    st.rerun()

    if active_plan.get("unscheduled"):
        st.markdown("**未排入**")
        for u in active_plan["unscheduled"]:
            with st.expander(f"{u['title']}｜{u['reason']}"):
                st.write(f"预计时长：{u['duration_min']} 分钟；截止：{u['deadline'] or '未设置'}")
                st.write("可以尝试：")
                for s in u.get("suggestions", []):
                    st.write(f"- {s}")

    if active_plan.get("deferred"):
        st.markdown("**今天不强行安排**")
        for d in active_plan["deferred"]:
            with st.expander(f"{d['title']}｜{d['reason']}"):
                st.write(f"预计时长：{d['duration_min']} 分钟；截止：{d['deadline'] or '未设置'}")
                st.caption("它会在更接近截止日期时进入当天日程，不需要今天硬塞。")

    st.divider()
    st.markdown("**全部任务**")
    if not tasks:
        st.info("暂无任务。")
    for t in tasks:
        with st.container(border=True):
            cols = st.columns([3.2, 1.2, 1.2, 0.9, 0.9])
            cols[0].markdown(f"**{t['title']}**")
            cols[1].caption(f"截止 {t['deadline'][5:16] if t['deadline'] else '未设置'}")
            cols[2].caption(f"{PRIORITY_LABELS.get(int(t['priority']), '中')}优先级")
            cols[3].caption(STATUS_LABELS.get(t["status"], t["status"]))
            if t["status"] == "pending":
                if cols[4].button("完成", key=f"all_done_{t['id']}"):
                    db.update_task_status(t["id"], "done")
                    db.add_checkin(t["id"], day, "done", note="任务列表打卡")
                    st.rerun()
            else:
                if cols[4].button("撤销", key=f"all_undo_{t['id']}"):
                    db.update_task_status(t["id"], "pending")
                    st.rerun()

# ---------------- 情绪陪伴 ----------------
if page == "记录":
    st.subheader("情绪陪伴")
    st.caption("它识别的是语言里的情绪线索，不是诊断。置信度低时会保留判断，不把猜测说成事实。")

    moods_7 = db.list_moods(days=7)
    if not moods_7:
        st.info("还没有情绪记录。在底部的「对话」里说一句今天的心情，这里就会有记录。")

    st.divider()
    st.markdown("**最近 7 天情绪轨迹**")
    if not moods_7:
        st.info("还没有情绪记录。")
    else:
        df = pd.DataFrame(moods_7)
        df["score"] = df["label"].map(MOOD_VALENCE).fillna(0.0)
        df["date"] = df["date"].astype(str)
        daily = df.groupby("date", as_index=False)["score"].mean()
        st.line_chart(daily.set_index("date")["score"])
        counts = df["label"].value_counts().rename(index=EMOTION_LABELS)
        st.bar_chart(counts)

    with st.expander("情绪误判？在这里纠正"):
        st.caption("纠正只修改标签，原始识别结果会保留在纠错记录里，方便以后回看。")
        label_keys = list(EMOTION_LABELS.keys())
        if not moods_7:
            st.info("还没有可以纠正的情绪记录。")
        for m in reversed(moods_7[-8:]):
            cols = st.columns([1.1, 3.2, 1.7, 0.8])
            cols[0].caption(f"{m['date'][5:]} {m['time']}")
            cols[1].markdown(m["text"])
            current_idx = label_keys.index(m["label"]) if m["label"] in label_keys else 0
            new_label = cols[2].selectbox(
                "改为",
                options=label_keys,
                index=current_idx,
                format_func=lambda k: EMOTION_LABELS[k],
                key=f"mood_fix_select_{m['id']}",
                label_visibility="collapsed",
            )
            if cols[3].button("保存", key=f"mood_fix_save_{m['id']}"):
                if new_label == m["label"]:
                    st.info("标签没有变化。")
                else:
                    db.update_mood_label(m["id"], new_label)
                    st.rerun()
        corrections = db.list_mood_corrections(days=30)
        if corrections:
            st.caption(f"近 30 天已纠正 {len(corrections)} 条，原始标签已保留。")

    st.caption(SAFETY_DISCLAIMER)

# ---------------- 晚间日记 ----------------
if page == "我的":
    with st.container(border=True):
        ucol1, ucol2 = st.columns([3, 1])
        ucol1.markdown(f"**{user['display_name']}** · 账号 {user['username']}")
        ucol1.caption("登录状态会保留，一天内再打开不用重新登录。想换账号就点右边。")
        if ucol2.button("退出登录", key="logout_in_page", use_container_width=True):
            do_logout()

    st.subheader("晚间日记")
    st.caption("日记只根据当天的任务、打卡和情绪记录生成；没有记录时，它会明确说“没有足够记录”，不会编。")
    if st.button("生成 / 刷新今日日记", key="gen_diary"):
        draft = evening_diary(
            day, tasks, checkins_today, moods_today, plan, memories, db.list_life_logs(day)
        )
        polished = llm.polish_diary(draft) if llm.available else None
        content = polished or draft
        db.save_diary(day, content)
        st.rerun()

    diary = db.get_diary(day)
    if diary:
        with st.container(border=True):
            show_text(diary["content"])
        st.download_button(
            "下载今日日记",
            data=diary["content"],
            file_name=f"diary_{day}.txt",
            mime="text/plain",
        )
    else:
        st.info("今天还没有生成日记。先完成一次打卡或记录心情，再点上面的按钮。")

    with st.expander("查看最近日记"):
        for d in db.list_diaries(limit=7):
            st.markdown(f"**{d['date']}**")
            show_text(d["content"][:1200])
            c1, c2, c3 = st.columns([1, 1, 2])
            if c1.button("修改", key=f"edit_diary_{d['id']}"):
                editing = st.session_state.get("diary_editing")
                st.session_state.diary_editing = None if editing == d["id"] else d["id"]
                st.rerun()
            if c2.button("删除", key=f"del_diary_{d['id']}"):
                db.delete_diary(d["id"])
                st.rerun()
            if st.session_state.get("diary_editing") == d["id"]:
                new_text = st.text_area(
                    "修改日记内容",
                    value=d["content"],
                    height=180,
                    key=f"diary_text_{d['id']}",
                )
                if st.button("保存修改", key=f"save_diary_{d['id']}"):
                    db.update_diary(d["id"], new_text)
                    st.session_state.diary_editing = None
                    st.success("已保存")
                    st.rerun()
            st.divider()

if page == "我的":
    st.divider()
    st.subheader("长期承诺")
    commitments_open = db.list_commitments()
    if not commitments_open:
        st.caption(
            "还没有长期承诺。可以在「对话」里说“这学期我要坚持早起”，我会记下来，"
            "每天简报里提醒你。"
        )
    for c in commitments_open:
        c1, c2, c3 = st.columns([4, 1, 1])
        c1.write(f"· {c['text']}")
        if c2.button("完成", key=f"done_commitment_{c['id']}"):
            db.update_commitment_status(c["id"], "done")
            st.rerun()
        if c3.button("删除", key=f"del_commitment_{c['id']}"):
            db.delete_commitment(c["id"])
            st.rerun()

    st.subheader("周复盘")
    stats = db.get_weekly_stats(7)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("完成任务", f"{stats['done_tasks']} / {stats['total_tasks']}")
    c2.metric("完成率", f"{stats['completion_rate']:.0%}")
    c3.metric("逾期任务", stats["overdue_tasks"])
    c4.metric("日程重排", stats["reschedules"])

    if st.button("生成最近 7 天复盘", key="gen_review"):
        st.session_state.review_text = weekly_review(stats, tasks, db.list_moods(days=7), 7)
    if st.session_state.review_text:
        with st.container(border=True):
            show_text(st.session_state.review_text)

    if stats["mood_counts"]:
        st.markdown("**情绪分布**")
        mood_series = pd.Series(stats["mood_counts"]).rename(index=EMOTION_LABELS)
        st.bar_chart(mood_series)

    checkins_all = db.list_checkins()
    if checkins_all:
        st.markdown("**每日打卡次数**")
        cdf = pd.DataFrame(checkins_all)
        st.bar_chart(cdf.groupby("date").size())

# ---------------- 设置与说明 ----------------
if page == "我的":
    st.subheader("设置与说明")
    st.markdown(
        """
        **运行方式**
        - 每个账号独立数据库：`data/users/user_<id>.db`，账号之间互不可见。
        - 离线模式：没有 API Key 也能完整使用，数据只写入本机。
        - API 模式：服务端 Key 由管理员配置；也可以在下面填个人 Key，仅本次浏览器会话有效。
        - 公开部署时请使用 HTTPS，并提醒用户不要填写真实姓名、住址、身份证号等敏感信息。

        **架构**
        感知（任务解析/生活流水/情绪识别）→ 画像（作息/精力/激励风格）→ 规划（约束排程/冲突重排）→
        记忆（每用户独立 SQLite）→ 工具（日历/待办/日记/统计）→ 执行（打卡/完成率）→ 反思（日记/周复盘）。

        **课程对应**
        - 选题五：心智日程陪伴智能体（现名「理理」，取“理清思路，安安心心”之意）
        - 核心功能：目标拆解、冲突重排、情绪识别与校准、执行追踪、长期记忆、生活流水、动态督促
        - 知识点：搜索/约束排程、逻辑约束校验、不确定性（置信度）、机器学习（朴素贝叶斯）、智能体记忆与画像
        - 伦理：非诊断、分级危机响应、隐私最小化、不诱导依赖
        """
    )

    st.divider()
    st.markdown("**个人 API Key（可选）**")
    personal_input = st.text_input(
        "API Key",
        value=st.session_state.get("personal_api_key", ""),
        type="password",
        key="personal_key_input",
        help="只保存在当前浏览器会话，不写入数据库。DeepSeek、智谱 GLM、通义千问兼容接口或本地 Ollama 都可以。",
    )
    base_input = st.text_input(
        "模型服务地址（可选）",
        value=st.session_state.get("personal_api_base", ""),
        key="personal_base_input",
        placeholder="https://api.deepseek.com/chat/completions",
        help="必须是完整的 chat/completions 地址；Ollama 可填 http://localhost:11434/v1/chat/completions。",
    )
    model_input = st.text_input(
        "模型名（可选）",
        value=st.session_state.get("personal_model", ""),
        key="personal_model_input",
        placeholder="deepseek-chat / glm-4-flash / qwen-plus",
        help="留空时使用服务端默认模型。",
    )
    if st.button("保存到本次会话", key="save_personal_key"):
        st.session_state.personal_api_key = personal_input.strip()
        st.session_state.personal_api_base = base_input.strip()
        st.session_state.personal_model = model_input.strip()
        st.success("已保存，下次刷新仍在本会话内有效。")
        st.rerun()
    if st.button("测试 API 连接", key="test_api"):
        test_client = LLMClient(
            personal_input.strip() or env_key,
            model=model_input.strip() or env_model or None,
            base_url=base_input.strip() or env_base or None,
        )
        if not test_client.available:
            st.warning("还没有配置 Key：可以先填个人 Key，或让管理员设置服务端 Key。")
        else:
            reply = test_client.chat(
                [{"role": "user", "content": "只回复两个字：可用"}], temperature=0, timeout=15
            )
            if reply:
                st.success(f"连接成功，模型返回：{reply[:40]}")
            else:
                st.error(f"连接失败：{test_client.last_error or '未知错误'}")
    if llm.last_error:
        st.caption(f"最近一次 API 调用失败：{llm.last_error}")

    st.divider()
    st.markdown("**智谱 Key（对话 + 读图）**")
    st.caption(
        "填一个 Key，对话会用 glm-4-flash，发图会用 glm-4v-flash，两个都有免费额度。"
        "在 open.bigmodel.cn 的「API Keys」里创建。"
    )
    glm_input = st.text_input(
        "智谱 API Key",
        value=st.session_state.get("glm_key", ""),
        type="password",
        key="glm_key_input",
        help="保存在本机，下次打开自动带上；不会写入数据库，也不会出现在导出文件里。",
    )
    if st.button("保存智谱 Key", key="save_glm_key"):
        st.session_state.glm_key = glm_input.strip()
        st.session_state.vision_key = glm_input.strip()
        if st.session_state.glm_key:
            if save_key_locally(st.session_state.glm_key):
                st.success("已保存到本机，下次打开理理不用再填。")
            else:
                st.success("已保存，本次运行期间有效。")
        else:
            st.info("已清空。")
        st.rerun()

    st.divider()
    st.markdown("**作息与督促风格**")
    sleep_start = st.text_input("通常几点睡", value=memories.get("sleep_start", "23:30"))
    sleep_end = st.text_input("通常几点起", value=memories.get("sleep_end", "07:00"))
    st.caption("排程会按这里的作息留出睡眠边界；格式为 HH:MM，例如 23:30。")
    style_options = ["温和", "自动", "督促"]
    current_style = memories.get("motivation_style", "温和")
    style_index = style_options.index(current_style) if current_style in style_options else 0
    style = st.selectbox("激励风格", style_options, index=style_index)
    st.caption(
        "“自动”会先温和，只有完成率低且出现连续拖延（逾期 ≥2 或频繁重排）时才加强督促；"
        "近期焦虑或疲惫较多时仍以劝休息为主。“督促”也会避免羞辱式表达。"
    )

    st.markdown("**四时段站内提醒**")
    st.caption("默认早 08:00、午 12:00、晚 18:00、睡前 22:30；只在打开页面时提醒一次，不推送通知。")
    reminder_inputs = {}
    rcols = st.columns(4)
    for idx, (slot, hhmm, slot_text) in enumerate(reminder_times(memories)):
        labels = {"morning": "早", "noon": "午", "evening": "晚", "sleep": "睡前"}
        reminder_inputs[slot] = rcols[idx].text_input(
            labels.get(slot, slot), value=hhmm, key=f"reminder_input_{slot}"
        )
    if st.button("保存到画像", key="save_profile"):
        valid = True
        for label, value in [("睡觉", sleep_start), ("起床", sleep_end)]:
            try:
                datetime.strptime(value, "%H:%M")
            except ValueError:
                valid = False
                st.error(f"{label}时间格式不对：{value}，请用 HH:MM。")
        if valid and sleep_start >= sleep_end:
            valid = False
            st.error("起床时间必须晚于睡觉时间，例如 23:30 睡、07:00 起。")
        for slot, hhmm in reminder_inputs.items():
            try:
                datetime.strptime(hhmm, "%H:%M")
            except ValueError:
                valid = False
                st.error(f"提醒时间格式不对：{hhmm}，请用 HH:MM。")
        if valid:
            db.set_memory("sleep_start", sleep_start)
            db.set_memory("sleep_end", sleep_end)
            db.set_memory("motivation_style", style)
            for slot, hhmm in reminder_inputs.items():
                db.set_memory(f"reminder_{slot}", hhmm)
            st.success("已保存到你的画像。下次对话和提醒会按这个设置调整。")
            st.rerun()

    st.divider()
    st.markdown("**数据导出**")
    st.download_button(
        "导出全部数据（JSON）",
        data=db.export_json(),
        file_name=f"companion_export_{day}.json",
        mime="application/json",
    )

    st.divider()
    st.markdown("**数据导入（手机与电脑之间搬数据）**")
    st.caption(
        "在手机上打开理理 →「我的」→ 导出全部数据 → 把 JSON 发到电脑 → 在这里导入。"
        "导入会覆盖当前账号的业务数据，账号本身保留。"
    )
    upload = st.file_uploader("选择导出的 JSON 文件", type=["json"], key="import_json")
    if upload is not None and st.button("导入到当前账号", key="do_import_json"):
        try:
            payload = json.loads(upload.getvalue().decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("文件内容不是导出的 JSON 对象")
            counts = db.import_dict(payload)
            detail = "、".join(f"{k} {v} 条" for k, v in counts.items() if v)
            st.success(f"导入完成：{detail or '没有可导入的记录'}")
            reset_chat_state()
            _time.sleep(0.8)
            st.rerun()
        except Exception as exc:
            st.error(f"导入失败：{exc}")

    st.divider()
    st.markdown("**AI 使用说明模板**")
    st.caption("按课程要求，提交前请把这份说明改成你的真实情况，并放在报告附录。")
    st.text_area("可直接复制、修改", AI_USAGE_TEMPLATE, height=320)

    st.divider()
    st.markdown("**清空数据**")
    confirm = st.checkbox("我确认要清空这个账号的全部任务、流水、情绪、日记与打卡记录")
    if st.button("清空我的数据", disabled=not confirm, key="wipe_all_settings"):
        db.clear_all()
        reset_chat_state()
        st.success("已清空，账号保留。")
        st.rerun()

    st.caption(SAFETY_DISCLAIMER)
