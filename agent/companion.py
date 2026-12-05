import re
from datetime import date, datetime

from .config import EMOTION_LABELS
from .db import Database
from .diary import evening_diary, morning_briefing, weekly_review
from .emotion import EmotionResult, analyze_emotion
from .llm import LLMClient
from .parser import parse_task_ai
from .safety import check_safety
from .scheduler import plan_day, window_from_memories


EMPATHY = {
    "positive": "听起来今天有一件事是顺的。先别急着进入下一件，花 10 秒把“我做对了什么”记下来，晚上复盘时你会需要这个证据。",
    "anxiety": "听起来你现在被“事情太多”压住了。先不做完整计划，只做一步：把今天剩下的任务分成“今天必须”和“可以明天”，只留 3 件。",
    "fatigue": "你今天已经很撑了。现在不需要再优化效率，先给自己 10 分钟的停机时间；今晚的最小版本是只完成一件能收尾的小事。",
    "sadness": "我在。你不需要马上解释清楚，也不用马上振作。要不要先从“今天最难受的一刻”说起？",
    "anger": "这件事确实让人上火。先把触发点写下来，等身体降下来再处理，避免在气头上做决定。",
    "neutral": "我在听。你可以继续说，或者我帮你把今天剩下的事理一理。",
}

PUSH = {
    "fatigue": "我知道你累。先不谈全天，只做 10 分钟：打开任务，做最小的一步；10 分钟后你可以选择停。",
    "neutral": "现在不用等状态变好。先做 10 分钟最小版本，做完再决定要不要继续；开始了就比空想强。",
}


def should_push(style: str, label: str, stats: dict) -> bool:
    """温和优先：只有显式选择“督促”，或出现连续拖延时才加强。"""
    if label not in PUSH:
        return False
    if style == "督促":
        return True
    if style != "自动":
        return False
    mood_counts = stats.get("mood_counts", {})
    if mood_counts.get("anxiety", 0) >= 2 or mood_counts.get("fatigue", 0) >= 2:
        return False
    procrastinating = (
        stats.get("overdue_tasks", 0) >= 2 or stats.get("reschedules", 0) >= 3
    )
    return procrastinating and stats.get("completion_rate", 1.0) < 0.5


class Companion:
    def __init__(self, db: Database, llm: LLMClient | None = None):
        self.db = db
        self.llm = llm or LLMClient()

    def _context(self, day: str) -> dict:
        tasks = self.db.list_tasks()
        events = self.db.list_fixed_events(day)
        moods = self.db.list_moods(day)
        memories = self.db.all_memories()
        commitments = self.db.list_commitments()
        day_start, day_end = window_from_memories(memories)
        plan = plan_day(tasks, events, day, day_start=day_start, day_end=day_end)
        return {
            "tasks": tasks,
            "events": events,
            "moods": moods,
            "memories": memories,
            "commitments": commitments,
            "plan": plan,
        }

    def _record_mood(self, text: str, day: str, result: EmotionResult) -> None:
        self.db.add_mood(
            day=day,
            time_str=datetime.now().strftime("%H:%M"),
            text=text,
            label=result.label,
            confidence=result.confidence,
            source="chat",
        )

    def _handle_add_task(self, text: str, day: str) -> dict:
        parsed = parse_task_ai(text, self.llm)
        if parsed.needs_clarification and not parsed.deadline:
            return {
                "type": "task_clarify",
                "text": f"我先记下了：“{parsed.title}”。{parsed.question}",
                "parsed": parsed,
            }
        task_id = self.db.add_task(
            title=parsed.title,
            duration_min=parsed.duration_min,
            deadline=parsed.deadline,
            priority=parsed.priority,
        )
        ctx = self._context(day)
        day_start, day_end = window_from_memories(ctx["memories"])
        plan = plan_day(ctx["tasks"], ctx["events"], day, day_start=day_start, day_end=day_end)
        for a in plan["assignments"]:
            self.db.update_task_schedule(a["task_id"], a["start"], a["end"])
        placed = next((a for a in plan["assignments"] if a["task_id"] == task_id), None)
        deadline_date = None
        if parsed.deadline:
            try:
                deadline_date = datetime.fromisoformat(parsed.deadline).date()
            except ValueError:
                deadline_date = None
        if placed:
            text_out = (
                f"已加入任务：“{parsed.title}”，预计 {parsed.duration_min} 分钟，"
                f"截止 {parsed.deadline or '未设置'}。我把它排在 {placed['start'][11:]}—{placed['end'][11:]}。"
            )
        elif deadline_date and deadline_date > date.fromisoformat(day):
            text_out = (
                f"已加入任务：“{parsed.title}”，预计 {parsed.duration_min} 分钟，"
                f"截止 {parsed.deadline}。它在未来到期，今天不强行塞进日程，我会在更接近截止时安排。"
            )
        else:
            text_out = (
                f"已加入任务：“{parsed.title}”，但今天的空档不够，暂时没有排进去。"
                "你可以压缩时长、顺延截止，或者把它拆成两步。"
            )
        return {"type": "task_added", "text": text_out, "parsed": parsed, "plan": plan}

    def _find_task(self, text: str) -> list[dict]:
        pending = [t for t in self.db.list_tasks(status="pending")]
        # 去掉“完成/打卡”这类动作词，避免把“完成”误当成任务名的一部分
        query = re.sub(r"^(我)?(已经)?(完成|做完了|打卡|搞定了)\s*", "", text).strip()
        direct = [t for t in pending if t["title"] in query or query in t["title"]]
        if direct:
            return sorted(direct, key=lambda t: -len(t["title"]))
        hits = []
        for t in pending:
            title = t["title"]
            # 两字片段重叠，足以处理“周报做完了”这类口语
            for i in range(len(title) - 1):
                if title[i:i + 2] in query:
                    hits.append(t)
                    break
        return hits

    def _handle_checkin(self, text: str, day: str) -> dict:
        hits = self._find_task(text)
        if len(hits) == 1:
            task = hits[0]
            self.db.update_task_status(task["id"], "done")
            self.db.add_checkin(task["id"], day, "done", note=text)
            return {"type": "checkin", "text": f"记下了：“{task['title']}”已完成。今天又少了一件。"}
        if len(hits) > 1:
            names = "、".join(t["title"] for t in hits[:4])
            return {"type": "checkin", "text": f"我找到几件可能的任务：{names}。你想标记哪一件完成？"}
        return {"type": "checkin", "text": "我没找到对应的待办任务。你可以在“任务与日程”里点完成，或者告诉我完整一点的任务名。"}

    def _handle_briefing(self, day: str, name: str) -> dict:
        ctx = self._context(day)
        text = morning_briefing(
            day, ctx["tasks"], ctx["plan"], ctx["moods"], ctx["memories"], ctx["commitments"], name
        )
        return {"type": "briefing", "text": text, "plan": ctx["plan"]}

    def _handle_diary(self, day: str) -> dict:
        ctx = self._context(day)
        checkins = self.db.list_checkins(day)
        draft = evening_diary(
            day,
            ctx["tasks"],
            checkins,
            ctx["moods"],
            ctx["plan"],
            ctx["memories"],
            self.db.list_life_logs(day),
        )
        polished = self.llm.polish_diary(draft) if self.llm.available else None
        content = polished or draft
        self.db.save_diary(day, content)
        return {"type": "diary", "text": content}

    def _handle_review(self, day: str) -> dict:
        ctx = self._context(day)
        stats = self.db.get_weekly_stats(7)
        text = weekly_review(stats, ctx["tasks"], ctx["moods"], 7)
        return {"type": "review", "text": text, "stats": stats}

    def respond(self, text: str, day: str | None = None, name: str = "你") -> dict:
        day = day or datetime.now().date().isoformat()
        text = (text or "").strip()
        if not text:
            return {"type": "chat", "text": "我在。你可以告诉我今天要做的事，或者现在的感受。"}

        safety = check_safety(text)
        if safety.level != "none":
            return {"type": safety.level, "text": safety.message, "safety": safety}

        if any(k in text for k in ["日记", "今天过得怎么样", "总结今天"]):
            return self._handle_diary(day)
        if any(k in text for k in ["复盘", "周复盘", "这周怎么样", "一周总结"]):
            return self._handle_review(day)
        if any(k in text for k in ["安排", "日程", "计划", "今天做什么", "今天干什么"]):
            return self._handle_briefing(day, name)
        if any(k in text for k in ["完成", "做完了", "打卡", "搞定了"]):
            return self._handle_checkin(text, day)
        if any(k in text for k in ["添加任务", "加个任务", "帮我记", "记一下", "提醒我", "要做", "要交", "截止", "安排一下"]):
            return self._handle_add_task(text, day)

        emotion = analyze_emotion(text)
        self._record_mood(text, day, emotion)
        style = self.db.get_memory("motivation_style", "温和")

        if self.llm.available:
            reply = self.llm.empathy_reply(text, emotion.label_zh, style)
            if reply:
                return {"type": "emotion", "text": reply, "emotion": emotion}

        prefix = f"你现在更像是“{emotion.label_zh}”（置信度 {emotion.confidence:.2f}）。"
        stats = self.db.get_weekly_stats(7) if style == "自动" else {}
        use_push = should_push(style, emotion.label, stats)
        base = PUSH[emotion.label] if use_push else EMPATHY.get(emotion.label, EMPATHY["neutral"])
        return {"type": "emotion", "text": prefix + base, "emotion": emotion}
