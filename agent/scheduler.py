from datetime import date, datetime, time, timedelta

from .config import BUFFER_MIN, DAY_END, DAY_START


def _parse_dt(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M")


def _day_bounds(day: str, day_start: str = DAY_START, day_end: str = DAY_END) -> tuple[datetime, datetime]:
    d = date.fromisoformat(day)
    try:
        start_time = time.fromisoformat(day_start)
        end_time = time.fromisoformat(day_end)
    except ValueError:
        start_time = time.fromisoformat(DAY_START)
        end_time = time.fromisoformat(DAY_END)
    if start_time >= end_time:
        start_time = time.fromisoformat(DAY_START)
        end_time = time.fromisoformat(DAY_END)
    return datetime.combine(d, start_time), datetime.combine(d, end_time)


def window_from_memories(memories: dict) -> tuple[str, str]:
    """从画像读取作息并转成排程窗口；缺失或格式不对时回退默认值。"""
    start = (memories.get("sleep_end") or DAY_START).strip()
    end = (memories.get("sleep_start") or DAY_END).strip()
    try:
        time.fromisoformat(start)
        time.fromisoformat(end)
    except ValueError:
        return DAY_START, DAY_END
    if start >= end:
        return DAY_START, DAY_END
    return start, end


def _ceil_five(dt: datetime) -> datetime:
    minute = (dt.minute + 4) // 5 * 5
    if minute >= 60:
        return dt.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    return dt.replace(minute=minute, second=0, microsecond=0)


def _merge_busy(slots: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    if not slots:
        return []
    slots = sorted(slots)
    merged = [slots[0]]
    for s, e in slots[1:]:
        last_s, last_e = merged[-1]
        if s <= last_e:
            merged[-1] = (last_s, max(last_e, e))
        else:
            merged.append((s, e))
    return merged


def free_slots(
    day: str,
    events: list[dict],
    now: datetime | None = None,
    buffer_min: int = BUFFER_MIN,
    day_start: str = DAY_START,
    day_end: str = DAY_END,
) -> list[tuple[datetime, datetime]]:
    day_start_dt, day_end_dt = _day_bounds(day, day_start, day_end)
    cursor = day_start_dt
    if now is not None and now.date().isoformat() == day:
        cursor = max(cursor, _ceil_five(now))
    if cursor >= day_end_dt:
        return []

    busy: list[tuple[datetime, datetime]] = []
    for ev in events:
        s = _parse_dt(ev.get("start", ""))
        e = _parse_dt(ev.get("end", ""))
        if s and e and e > day_start_dt and s < day_end_dt:
            busy.append((max(s, day_start_dt), min(e, day_end_dt)))
    busy = _merge_busy(busy)

    slots: list[tuple[datetime, datetime]] = []
    pos = cursor
    for s, e in busy:
        if s > pos:
            slots.append((pos, s))
        pos = max(pos, e)
    if pos < day_end_dt:
        slots.append((pos, day_end_dt))

    result = []
    for s, e in slots:
        if (e - s).total_seconds() >= max(5, buffer_min):
            result.append((s, e))
    return result


def _take_slot(
    slots: list[tuple[datetime, datetime]], duration_min: int, latest: datetime
) -> tuple[datetime, datetime] | None:
    for idx, (s, e) in enumerate(slots):
        end = s + timedelta(minutes=duration_min)
        if end <= e and end <= latest:
            remaining = []
            if end + timedelta(minutes=BUFFER_MIN) < e:
                remaining.append((end + timedelta(minutes=BUFFER_MIN), e))
            return (s, end), remaining, idx
    return None


def plan_day(
    tasks: list[dict],
    events: list[dict],
    day: str,
    now: datetime | None = None,
    buffer_min: int = BUFFER_MIN,
    day_start: str = DAY_START,
    day_end: str = DAY_END,
) -> dict:
    """按优先级 + 截止时间 + 空档做启发式排程，并返回冲突与未排入任务。"""
    now = now or datetime.now()
    day_start_dt, day_end_dt = _day_bounds(day, day_start, day_end)
    slots = free_slots(
        day, events, now=now, buffer_min=buffer_min, day_start=day_start, day_end=day_end
    )

    def deadline_key(t: dict) -> str:
        return t.get("deadline") or "9999-12-31 23:59"

    pending = [
        t for t in tasks
        if t.get("status", "pending") == "pending"
    ]

    def due_today(task: dict) -> bool:
        dl = _parse_dt(task.get("deadline", ""))
        return bool(dl and dl.date().isoformat() <= day)

    pending.sort(
        key=lambda t: (
            0 if due_today(t) else 1,
            -int(t.get("priority", 2)),
            deadline_key(t),
            int(t.get("duration_min", 30)),
        )
    )

    assignments: list[dict] = []
    unscheduled: list[dict] = []
    deferred: list[dict] = []
    conflicts: list[dict] = []

    for task in pending:
        duration = max(5, int(task.get("duration_min", 30)))
        deadline = _parse_dt(task.get("deadline", ""))

        if deadline and deadline.date().isoformat() < day:
            latest = day_end_dt
            conflicts.append({
                "task_id": task["id"],
                "title": task["title"],
                "type": "overdue",
                "message": f"“{task['title']}”已逾期，建议今天优先处理或调整截止时间。",
            })
        elif deadline and deadline.date().isoformat() == day:
            latest = min(deadline, day_end_dt)
        else:
            latest = day_end_dt

        picked = _take_slot(slots, duration, latest)
        if picked:
            (start, end), remaining, idx = picked
            assignments.append({
                "task_id": task["id"],
                "title": task["title"],
                "priority": int(task.get("priority", 2)),
                "start": _fmt(start),
                "end": _fmt(end),
                "duration_min": duration,
            })
            slots = slots[:idx] + remaining + slots[idx + 1:]
            continue

        if not due_today(task):
            deferred.append({
                "task_id": task["id"],
                "title": task["title"],
                "duration_min": duration,
                "deadline": task.get("deadline", ""),
                "reason": "截止日期在未来，今天不强行安排",
            })
            continue

        if deadline and deadline < now:
            reason = "截止时间已过"
        elif deadline and deadline.date().isoformat() == day:
            reason = "截止前剩余空档不够"
        else:
            reason = "今天没有足够空档"
        unscheduled.append({
            "task_id": task["id"],
            "title": task["title"],
            "duration_min": duration,
            "deadline": task.get("deadline", ""),
            "reason": reason,
            "suggestions": [
                f"把时长压缩到 {max(10, duration // 2)} 分钟以内",
                "把截止时间顺延到今天之后",
                "拆成两个 15-25 分钟的小步骤",
            ],
        })
        conflicts.append({
            "task_id": task["id"],
            "title": task["title"],
            "type": "no_slot",
            "message": f"“{task['title']}”未能排入：{reason}。",
        })

    assignments.sort(key=lambda a: a["start"])
    return {
        "day": day,
        "assignments": assignments,
        "unscheduled": unscheduled,
        "deferred": deferred,
        "conflicts": conflicts,
        "free_slots": [(_fmt(s), _fmt(e)) for s, e in slots],
        "day_start": _fmt(day_start_dt),
        "day_end": _fmt(day_end_dt),
    }


def timeline(plan: dict, events: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for ev in events:
        rows.append({
            "kind": "固定",
            "title": ev["title"],
            "start": ev["start"],
            "end": ev["end"],
            "location": ev.get("location", ""),
        })
    for a in plan.get("assignments", []):
        rows.append({
            "kind": "任务",
            "title": a["title"],
            "start": a["start"],
            "end": a["end"],
            "location": "",
            "task_id": a["task_id"],
            "priority": a["priority"],
        })
    rows.sort(key=lambda r: r["start"])
    return rows
