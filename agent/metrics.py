"""可复现的量化指标计算，供报告和测试脚本使用。"""

from datetime import datetime

from .config import DAY_END, DAY_START
from .scheduler import plan_day


def completion_rate(tasks: list[dict]) -> dict:
    total = len(tasks)
    done = sum(1 for t in tasks if t.get("status") == "done")
    return {
        "done": done,
        "total": total,
        "rate": (done / total) if total else 0.0,
    }


def scheduling_success_rate(
    tasks: list[dict],
    events: list[dict],
    day: str,
    now: datetime | None = None,
    day_start: str = DAY_START,
    day_end: str = DAY_END,
) -> dict:
    """当天到期或已逾期的待办任务中，成功排入时间线的比例。"""
    pending = []
    for task in tasks:
        if task.get("status", "pending") != "pending":
            continue
        deadline = (task.get("deadline") or "")[:10]
        if deadline and deadline <= day:
            pending.append(task)
    if not pending:
        return {"scheduled": 0, "total": 0, "rate": 1.0}
    plan = plan_day(
        tasks, events, day, now=now, day_start=day_start, day_end=day_end
    )
    assigned = {a["task_id"] for a in plan.get("assignments", [])}
    scheduled = sum(1 for task in pending if task["id"] in assigned)
    return {
        "scheduled": scheduled,
        "total": len(pending),
        "rate": scheduled / len(pending),
    }


def life_log_completeness(logs: list[dict]) -> dict:
    """有记录的天里，同时具备起床、至少一餐、睡觉记录的比例。"""
    by_day: dict[str, set[str]] = {}
    for log in logs:
        by_day.setdefault(log["date"], set()).add(log["category"])
    if not by_day:
        return {"complete_days": 0, "days": 0, "rate": 0.0}
    required = {"wake", "meal", "sleep"}
    complete = sum(1 for categories in by_day.values() if required <= categories)
    return {
        "complete_days": complete,
        "days": len(by_day),
        "rate": complete / len(by_day),
    }


def mood_accuracy(labels: list[str], predictions: list[str]) -> dict:
    if not labels or len(labels) != len(predictions):
        return {"correct": 0, "total": 0, "accuracy": 0.0, "confusion": {}}
    correct = sum(1 for gold, pred in zip(labels, predictions) if gold == pred)
    confusion: dict[str, dict[str, int]] = {}
    for gold, pred in zip(labels, predictions):
        confusion.setdefault(gold, {})
        confusion[gold][pred] = confusion[gold].get(pred, 0) + 1
    return {
        "correct": correct,
        "total": len(labels),
        "accuracy": correct / len(labels),
        "confusion": confusion,
    }


def build_report(db, day: str, days: int = 7, now: datetime | None = None) -> dict:
    """从某个用户的数据库汇总报告所需指标。"""
    memories = db.all_memories()
    day_start = memories.get("sleep_end", DAY_START)
    day_end = memories.get("sleep_start", DAY_END)
    tasks = db.list_tasks()
    events = db.list_fixed_events(day)
    logs = db.list_life_logs(days=days)
    moods = db.list_moods(days=days)
    return {
        "day": day,
        "days": days,
        "completion": completion_rate(tasks),
        "scheduling": scheduling_success_rate(
            tasks, events, day, now=now, day_start=day_start, day_end=day_end
        ),
        "life_logs": life_log_completeness(logs),
        "mood_counts": {
            label: sum(1 for m in moods if m["label"] == label)
            for label in {m["label"] for m in moods}
        },
        "mood_total": len(moods),
    }
