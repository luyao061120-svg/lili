# -*- coding: utf-8 -*-
"""把长期目标拆成里程碑和每日任务；优先用大模型，失败时退回规则模板。"""

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .llm import LLMClient


@dataclass
class GoalPlan:
    goal: str
    milestones: list[str]
    tasks: list[dict] = field(default_factory=list)
    source: str = "rule"
    note: str = ""


def _clean(text: str, limit: int = 40) -> str:
    text = re.sub(r"\s+", "", (text or "").strip())
    text = text.strip("，。；、：:")
    return text[:limit]


def _parse_date(value) -> date | None:
    if isinstance(value, date):
        return value
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _fallback(goal: str, deadline: date, daily_minutes: int, today: date) -> GoalPlan:
    days = max(1, (deadline - today).days + 1)
    if any(k in goal for k in ("论文", "写作", "报告")):
        titles = ["列出提纲和验收标准", "写完第一版初稿", "补数据和引用", "通读修改并检查格式", "提交前最后检查"]
    elif any(k in goal for k in ("考试", "复习", "备考")):
        titles = ["整理知识点清单", "过一遍重点章节", "做一套限时练习", "复盘错题和薄弱点", "考前最后过一遍"]
    elif any(k in goal for k in ("答辩", "汇报", "演示")):
        titles = ["梳理汇报主线", "准备幻灯片和讲稿", "计时试讲一遍", "根据反馈修改", "正式前再走一遍"]
    else:
        titles = ["明确目标和验收标准", "收集资料并列出步骤", "完成核心部分", "检查并补齐细节", "提交或交付前复查"]

    count = min(len(titles), max(3, min(6, days)))
    per_task = max(20, min(90, daily_minutes // 2))
    tasks = []
    for i in range(count):
        offset = min(i, days - 1)
        due = today + timedelta(days=offset)
        tasks.append({
            "title": _clean(titles[i]) or f"{_clean(goal, 20)}第{i + 1}步",
            "duration_min": per_task,
            "deadline": f"{due.isoformat()} 20:00",
            "priority": 3 if i == 0 else 2,
            "category": "目标拆解",
        })
    return GoalPlan(
        goal=goal,
        milestones=["明确验收标准", "完成核心内容", "检查与提交"],
        tasks=tasks,
        source="rule",
        note="未配置可用模型或模型输出无法解析，使用规则模板拆解。",
    )


def _parse_llm_json(text: str) -> dict | None:
    if not text:
        return None
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(cleaned[start:end + 1])
            except json.JSONDecodeError:
                return None
    return None


def decompose_goal(
    goal: str,
    deadline,
    daily_minutes: int,
    llm: LLMClient | None = None,
    today: date | None = None,
) -> GoalPlan:
    goal = (goal or "").strip()
    today = today or date.today()
    deadline_date = _parse_date(deadline) or (today + timedelta(days=7))
    if deadline_date < today:
        deadline_date = today
    daily_minutes = max(15, min(480, int(daily_minutes or 90)))

    llm = llm or LLMClient.from_env()
    raw = llm.decompose_goal(goal, deadline_date.isoformat(), daily_minutes, today.isoformat())
    data = _parse_llm_json(raw) if raw else None
    if not data:
        return _fallback(goal, deadline_date, daily_minutes, today)

    milestones = [
        _clean(str(x), 60) for x in (data.get("milestones") or []) if str(x).strip()
    ][:6]
    tasks = []
    for item in (data.get("tasks") or [])[:12]:
        if not isinstance(item, dict):
            continue
        title = _clean(str(item.get("title", "")), 40)
        if not title:
            continue
        try:
            duration = int(item.get("duration_min", 30))
        except (TypeError, ValueError):
            duration = 30
        duration = max(10, min(240, duration))
        try:
            priority = int(item.get("priority", 2))
        except (TypeError, ValueError):
            priority = 2
        priority = max(1, min(3, priority))
        due = _parse_date(item.get("deadline")) or deadline_date
        if due < today:
            due = today
        if due > deadline_date:
            due = deadline_date
        tasks.append({
            "title": title,
            "duration_min": duration,
            "deadline": f"{due.isoformat()} 20:00",
            "priority": priority,
            "category": _clean(str(item.get("category", "目标拆解")), 20) or "目标拆解",
        })
    if not tasks:
        return _fallback(goal, deadline_date, daily_minutes, today)
    if not milestones:
        milestones = ["明确验收标准", "完成核心内容", "检查与提交"]
    return GoalPlan(
        goal=goal,
        milestones=milestones,
        tasks=tasks,
        source="llm",
        note="由大模型拆解，已按日期、时长和优先级做下限/上限校验。",
    )
