from datetime import datetime

DEFAULT_SLOTS = [
    ("morning", "08:00", "早上好。今天最重要的一件事是什么？先写下第一小步。"),
    ("noon", "12:00", "中午了。吃饭了吗？下午只保留一件必须完成的事。"),
    ("evening", "18:00", "傍晚了。今天完成了什么？还没做的，挑一件留到明天。"),
    ("sleep", "22:30", "准备睡了。今天不用全部做完，把明天第一件事写下来就收工。"),
]


def _slot_time(memories: dict, slot: str, default: str) -> str:
    return memories.get(f"reminder_{slot}", default)


def reminder_times(memories: dict) -> list[tuple[str, str, str]]:
    return [(slot, _slot_time(memories, slot, default), text) for slot, default, text in DEFAULT_SLOTS]


def current_reminder(now: datetime, memories: dict) -> dict | None:
    """返回当前已到点、且今天还没展示过的最新一条站内提醒。"""
    shown = memories.get("reminder_last_shown", "")
    today = now.date().isoformat()
    due = []
    for slot, default, text in DEFAULT_SLOTS:
        hhmm = _slot_time(memories, slot, default)
        try:
            hour, minute = map(int, hhmm.split(":"))
        except ValueError:
            continue
        slot_dt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if now >= slot_dt:
            due.append({"slot": slot, "time": hhmm, "text": text, "key": f"{today}:{slot}"})
    if not due:
        return None
    latest = due[-1]
    return None if shown == latest["key"] else latest


def mark_shown(db, reminder: dict) -> None:
    db.set_memory("reminder_last_shown", reminder["key"])
