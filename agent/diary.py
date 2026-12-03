from datetime import date, datetime, timedelta

from .config import EMOTION_LABELS, PRIORITY_LABELS

MOOD_VALENCE = {
    "positive": 1.0,
    "neutral": 0.0,
    "fatigue": -0.4,
    "anxiety": -0.8,
    "anger": -0.9,
    "sadness": -1.0,
}


def _task_line(task: dict) -> str:
    deadline = task.get("deadline", "")
    when = f"，截止 {deadline[5:16]}" if deadline else ""
    return f"{task['title']}（{task.get('duration_min', 30)} 分钟{when}）"


def morning_briefing(
    day: str,
    tasks: list[dict],
    plan: dict,
    moods: list[dict],
    memories: dict,
    commitments: list[dict],
    name: str = "你",
) -> str:
    assigned_ids = {a["task_id"] for a in plan.get("assignments", [])}
    today_tasks = [
        t for t in tasks
        if t["id"] in assigned_ids or (t.get("deadline", "").startswith(day))
    ]
    seen = set()
    unique_tasks = []
    for t in today_tasks:
        if t["id"] not in seen:
            seen.add(t["id"])
            unique_tasks.append(t)

    count = len(unique_tasks)
    done = sum(1 for t in unique_tasks if t.get("status") == "done")
    top = sorted(unique_tasks, key=lambda t: (-int(t.get("priority", 2)), t.get("deadline", "")))[:3]

    hour = datetime.now().hour
    greeting = "早上好" if hour < 11 else ("下午好" if hour < 18 else "晚上好")
    lines = [f"{name}，{greeting}。今天一共 {count} 件事，已经完成 {done} 件。"]

    if count >= 8:
        lines.append("今天任务很满。先不要想着全部做完，只抓住最重要的 3 件；完成一件就划掉一件，剩下的可以往后放。")
    elif count <= 3:
        lines.append("今天节奏相对轻，可以把最重要的一件事做深一点，不用把空隙填满。")
    else:
        lines.append("今天的任务量中等，建议先做最费脑的一件，再处理零碎事务。")

    if top:
        lines.append("优先顺序建议：")
        for i, t in enumerate(top, 1):
            lines.append(f"{i}. {_task_line(t)}")

    first = plan.get("assignments", [])
    if first:
        lines.append(f"今天第一个已排入的时间段是 {first[0]['start'][11:]}，先从这个开始。")

    if plan.get("conflicts"):
        lines.append(f"另外有 {len(plan['conflicts'])} 处冲突，我已经在“任务与日程”里标出来了。")

    if commitments:
        lines.append(f"别忘了你之前的承诺：{commitments[0]['text']}。")

    if moods:
        last = moods[-1]
        lines.append(f"你最近一次记录的心情是“{EMOTION_LABELS.get(last['label'], last['label'])}”，今天也记得先照顾一下自己。")
    else:
        lines.append("开始之前，先花 10 秒告诉我：你现在是紧张、累，还是还好？")

    style = memories.get("encouragement_style", "")
    if "具体" in style:
        lines.append("不用给自己打空泛的鸡血，今天只要求自己完成第一个 25 分钟。")

    return "\n".join(lines)


def evening_diary(
    day: str,
    tasks: list[dict],
    checkins: list[dict],
    moods: list[dict],
    plan: dict,
    memories: dict,
    life_logs: list[dict] | None = None,
) -> str:
    done_ids = {c["task_id"] for c in checkins if c["status"] == "done" and c.get("task_id")}
    done_tasks = [t for t in tasks if t["id"] in done_ids]
    assigned_ids = {a["task_id"] for a in plan.get("assignments", [])}
    pending_tasks = [
        t for t in tasks
        if t["id"] in assigned_ids and t["id"] not in done_ids and t.get("status") == "pending"
    ]

    if not checkins and not moods and not life_logs:
        return (
            f"【{day} 晚间日记】\n\n"
            "今天还没有足够的记录。可以先在“今日”里完成一次打卡，或者记录一句现在的心情，"
            "我再帮你把今天串起来。日记只根据你的真实记录生成，不会替你编。"
        )

    lines = [f"【{day} 晚间日记】", ""]

    if done_tasks:
        lines.append(f"今天你完成了 {len(done_tasks)} 件事：")
        for t in done_tasks:
            lines.append(f"- {t['title']}")
    else:
        lines.append("今天还没有标记完成的任务。没关系的，先把“没完成”如实记下来，比假装完成更有用。")

    if pending_tasks:
        lines.append("")
        lines.append("还没有收尾的是：")
        for t in sorted(pending_tasks, key=lambda x: -int(x.get("priority", 2))):
            lines.append(f"- {t['title']}（{PRIORITY_LABELS.get(int(t.get('priority', 2)), '中')}优先级）")

    if life_logs:
        lines.append("")
        lines.append("今天的生活流水：")
        total_spend = 0.0
        for log in life_logs:
            amount = float(log.get("amount") or 0)
            total_spend += amount
            suffix = f"（{amount:.0f} 元）" if amount else ""
            line = f"- {log['time']} {log['content']}{suffix}"
            details = []
            for key, label in [
                ("location", "地点"),
                ("person", "人物"),
                ("cause", "起因"),
                ("process", "经过"),
                ("result", "结果"),
            ]:
                value = (log.get(key) or "").strip()
                if value:
                    details.append(f"{label}：{value}")
            if details:
                line += "；" + "；".join(details)
            lines.append(line)
        if total_spend:
            lines.append(f"今天记录的花费合计：{total_spend:.0f} 元。")

    if moods:
        lines.append("")
        lines.append("今天的情绪轨迹：")
        for m in moods:
            lines.append(f"- {m['time']} {EMOTION_LABELS.get(m['label'], m['label'])}（置信度 {m['confidence']:.2f}）：{m['text']}")
    else:
        lines.append("")
        lines.append("今天没有记录心情。如果现在愿意，可以用一句话补上。")

    if checkins:
        first = checkins[0].get("created_at", "")
        last = checkins[-1].get("created_at", "")
        if first and last:
            lines.append("")
            lines.append(f"今天第一次打卡在 {first[11:16]}，最后一次在 {last[11:16]}。")

    lines.append("")
    if moods and any(m["label"] == "anxiety" for m in moods):
        lines.append("睡前问自己：今天最让你焦虑的那件事，明天可以拆成哪一小步？")
    elif moods and any(m["label"] == "fatigue" for m in moods):
        lines.append("睡前问自己：今天有没有哪一刻，其实可以停下来休息，但我硬撑过去了？")
    else:
        lines.append("睡前问自己：今天哪一刻最有成就感？把它记住，明天可以复制。")

    if pending_tasks:
        top = max(pending_tasks, key=lambda x: int(x.get("priority", 2)))
        lines.append(f"明天只抓一件最重要的事：{top['title']}。")

    lines.append("")
    lines.append("今天就到这里。你不需要把每一天都过成高分，能如实记录就已经在往前走了。")
    return "\n".join(lines)


def weekly_review(stats: dict, tasks: list[dict], moods: list[dict], days: int = 7) -> str:
    total = stats.get("total_tasks", 0)
    done = stats.get("done_tasks", 0)
    rate = stats.get("completion_rate", 0.0)
    mood_counts = stats.get("mood_counts", {})
    reschedules = stats.get("reschedules", 0)

    lines = [f"【最近 {days} 天复盘】", ""]
    lines.append(f"任务完成：{done} / {total}，完成率 {rate:.0%}；待完成 {stats.get('pending_tasks', 0)} 件，逾期 {stats.get('overdue_tasks', 0)} 件。")
    lines.append(f"打卡次数：{stats.get('checkins', 0)} 次；日程重排累计 {reschedules} 次。")

    if mood_counts:
        mood_text = "、".join(
            f"{EMOTION_LABELS.get(k, k)} {v} 次" for k, v in sorted(mood_counts.items(), key=lambda x: -x[1])
        )
        lines.append(f"情绪分布：{mood_text}。")
    else:
        lines.append("情绪记录：本周还没有记录。")

    lines.append("")
    lines.append("下周调整建议：")
    suggestions = []
    if total == 0:
        suggestions.append("先不要追求做很多，每天只安排 1-2 件真正重要的事。")
    elif rate < 0.5:
        suggestions.append("完成率偏低，下周把每日任务上限降到 3 件，先保证完成，再谈加量。")
    elif rate < 0.75:
        suggestions.append("完成率中等，建议给每个任务预估时长加 20% 缓冲，减少连锁重排。")
    else:
        suggestions.append("完成率不错，可以保持当前任务量，但别把空隙全部填满。")

    if mood_counts.get("anxiety", 0) >= 2:
        suggestions.append("焦虑出现较多，在日程里固定 20 分钟空白缓冲，不把时间排满。")
    if mood_counts.get("fatigue", 0) >= 2:
        suggestions.append("疲惫出现较多，把高强度任务放在上午，晚上只留低强度收尾。")
    if reschedules >= 3:
        suggestions.append("重排次数偏多，说明任务时长估计偏乐观，下次预估时直接加 20%。")
    if stats.get("overdue_tasks", 0) >= 2:
        suggestions.append("逾期任务偏多，先处理最老的一件，或者明确取消它，不要一直挂着。")

    for s in suggestions:
        lines.append(f"- {s}")

    pending = [t for t in tasks if t.get("status") == "pending"]
    if pending:
        top = sorted(pending, key=lambda t: (-int(t.get("priority", 2)), t.get("deadline", "")))[:3]
        lines.append("")
        lines.append("下周优先处理：")
        for t in top:
            lines.append(f"- {_task_line(t)}")

    lines.append("")
    lines.append("复盘不是审判。它只用来回答一个问题：下周的哪一件事，值得你少做一点别的？")
    return "\n".join(lines)
