import json
import sqlite3
from datetime import date, datetime, time, timedelta
from pathlib import Path

from .config import DB_PATH


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _combine(day: str, hhmm: str) -> str:
    return f"{day} {hhmm}:00"


class Database:
    """本地 SQLite 存储。所有数据默认只保存在本机。"""

    def __init__(self, path: str | Path = DB_PATH):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.init_schema()

    def init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                duration_min INTEGER NOT NULL DEFAULT 30,
                deadline TEXT,
                priority INTEGER NOT NULL DEFAULT 2,
                category TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                scheduled_start TEXT,
                scheduled_end TEXT,
                reschedule_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS fixed_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                start TEXT NOT NULL,
                end TEXT NOT NULL,
                location TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS checkins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER,
                date TEXT NOT NULL,
                status TEXT NOT NULL,
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS moods (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                time TEXT NOT NULL,
                text TEXT NOT NULL,
                label TEXT NOT NULL,
                confidence REAL NOT NULL,
                source TEXT DEFAULT 'offline',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS diaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL UNIQUE,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS memories (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS commitments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                date TEXT,
                status TEXT DEFAULT 'open',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS life_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                time TEXT NOT NULL,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                amount REAL,
                location TEXT DEFAULT '',
                person TEXT DEFAULT '',
                cause TEXT DEFAULT '',
                process TEXT DEFAULT '',
                result TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS mood_corrections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mood_id INTEGER NOT NULL,
                old_label TEXT NOT NULL,
                new_label TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                day TEXT NOT NULL,
                ts TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                kind TEXT DEFAULT '',
                image TEXT DEFAULT '',
                source_text TEXT DEFAULT '',
                reasoning TEXT DEFAULT ''
            );
            """
        )
        self._migrate_life_logs()
        self._migrate_chat_messages()
        self.conn.commit()

    def _migrate_life_logs(self) -> None:
        """给旧数据库补上生活流水的结构化字段。"""
        existing = {r["name"] for r in self.conn.execute("PRAGMA table_info(life_logs)").fetchall()}
        for column in ["location", "person", "cause", "process", "result"]:
            if column not in existing:
                self.conn.execute(f"ALTER TABLE life_logs ADD COLUMN {column} TEXT DEFAULT ''")

    def _migrate_chat_messages(self) -> None:
        """给旧数据库补上对话的思考过程字段。"""
        existing = {r["name"] for r in self.conn.execute("PRAGMA table_info(chat_messages)").fetchall()}
        if "reasoning" not in existing:
            self.conn.execute("ALTER TABLE chat_messages ADD COLUMN reasoning TEXT DEFAULT ''")

    # ---------- 初始化与示例数据 ----------
    def is_empty(self) -> bool:
        tasks = self.conn.execute("SELECT COUNT(*) AS c FROM tasks").fetchone()["c"]
        events = self.conn.execute("SELECT COUNT(*) AS c FROM fixed_events").fetchone()["c"]
        return tasks == 0 and events == 0

    def reset_and_seed(self, today: date | None = None) -> None:
        self.clear_all()
        self.seed_demo(today or date.today())

    def clear_all(self) -> None:
        """清空当前账号的全部业务数据，账号本身保留。"""
        for table in [
            "tasks", "fixed_events", "checkins", "moods", "diaries",
            "memories", "commitments", "life_logs", "mood_corrections", "chat_messages",
        ]:
            self.conn.execute(f"DELETE FROM {table}")
        self.conn.commit()

    def seed_demo(self, today: date | None = None) -> None:
        today = today or date.today()
        yesterday = today - timedelta(days=1)
        tomorrow = today + timedelta(days=1)
        day = today.isoformat()

        def deadline_today(hhmm: str, after_minutes: int) -> str:
            dt = datetime.combine(today, time.fromisoformat(hhmm))
            now_dt = datetime.now()
            if today == now_dt.date() and dt <= now_dt + timedelta(minutes=15):
                dt = min(
                    now_dt + timedelta(minutes=after_minutes),
                    datetime.combine(today, time(23, 59)),
                )
            return dt.strftime("%Y-%m-%d %H:%M")

        events = [
            ("人工智能原理与应用", _combine(day, "09:00"), _combine(day, "11:00"), "教学楼 A301"),
            ("小组讨论", _combine(day, "14:00"), _combine(day, "15:30"), "图书馆研讨间"),
            ("健身", _combine(day, "19:00"), _combine(day, "20:00"), "体育馆"),
            ("课程", _combine(tomorrow.isoformat(), "10:00"), _combine(tomorrow.isoformat(), "11:30"), "教学楼 B202"),
        ]
        self.conn.executemany(
            "INSERT INTO fixed_events(title, start, end, location) VALUES (?, ?, ?, ?)", events
        )

        tasks = [
            ("给导师发周报", 30, deadline_today("18:00", 60), 3, "科研"),
            ("完成人工智能大作业需求分析", 90, _combine(tomorrow.isoformat(), "23:59"), 3, "课程"),
            ("整理报销材料", 45, _combine((today + timedelta(days=2)).isoformat(), "23:59"), 2, "事务"),
            ("读一篇论文并做笔记", 60, _combine((today + timedelta(days=4)).isoformat(), "23:59"), 2, "科研"),
            ("健身 30 分钟", 30, deadline_today("21:00", 90), 1, "健康"),
            ("回复小组群消息", 20, deadline_today("20:00", 75), 1, "协作"),
        ]
        now = _now_iso()
        self.conn.executemany(
            "INSERT INTO tasks(title, duration_min, deadline, priority, category, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            [(t[0], t[1], t[2], t[3], t[4], now) for t in tasks],
        )

        moods = [
            (day, "08:30", "早上起来有点焦虑，感觉事情堆在一起", "anxiety", 0.78, "offline"),
            (day, "12:40", "上午把最难的部分推进了，稍微轻松一点", "positive", 0.72, "offline"),
            (yesterday.isoformat(), "22:10", "有点累，但还是把该做的做了", "fatigue", 0.66, "offline"),
        ]
        self.conn.executemany(
            "INSERT INTO moods(date, time, text, label, confidence, source, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(m[0], m[1], m[2], m[3], m[4], m[5], now) for m in moods],
        )

        life_logs = [
            (day, "07:20", "wake", "7:20 起床，睡了大概 7 小时", None),
            (day, "08:00", "meal", "早餐：豆浆和包子", 12.0),
            (day, "12:30", "meal", "午餐：食堂牛肉面", 18.0),
            (day, "19:00", "meal", "晚餐：和室友吃麻辣烫", 26.0),
            (day, "21:10", "talk", "和室友聊了十分钟，心情松了一点", None),
            (yesterday.isoformat(), "23:40", "sleep", "23:40 睡觉", None),
        ]
        self.conn.executemany(
            "INSERT INTO life_logs(date, time, category, content, amount, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            [(x[0], x[1], x[2], x[3], x[4], now) for x in life_logs],
        )

        memories = [
            ("preferred_focus_time", "上午"),
            ("sleep_target", "23:30"),
            ("avoid", "晚上安排高强度任务"),
            ("encouragement_style", "具体、不空泛、先肯定再建议"),
        ]
        self.conn.executemany(
            "INSERT OR REPLACE INTO memories(key, value, updated_at) VALUES (?, ?, ?)",
            [(k, v, now) for k, v in memories],
        )
        self.conn.execute(
            "INSERT INTO commitments(text, date, status, created_at) VALUES (?, ?, 'open', ?)",
            ("周五前给导师发论文初稿", (today + timedelta(days=(4 - today.weekday()) % 7 or 7)).isoformat(), now),
        )
        self.conn.commit()

    # ---------- 任务 ----------
    def add_task(
        self,
        title: str,
        duration_min: int = 30,
        deadline: str = "",
        priority: int = 2,
        category: str = "",
    ) -> int:
        cur = self.conn.execute(
            "INSERT INTO tasks(title, duration_min, deadline, priority, category, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (title, max(5, int(duration_min)), deadline, priority, category, _now_iso()),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def list_tasks(self, status: str | None = None) -> list[dict]:
        sql = "SELECT * FROM tasks"
        params: list = []
        if status:
            sql += " WHERE status = ?"
            params.append(status)
        sql += " ORDER BY status ASC, priority DESC, deadline ASC, id ASC"
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def get_task(self, task_id: int) -> dict | None:
        row = self.conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return dict(row) if row else None

    def update_task_status(self, task_id: int, status: str) -> None:
        self.conn.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))
        self.conn.commit()

    def update_task_schedule(self, task_id: int, start: str | None, end: str | None) -> None:
        row = self.conn.execute(
            "SELECT scheduled_start, scheduled_end FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        if row and row["scheduled_start"] == start and row["scheduled_end"] == end:
            return
        self.conn.execute(
            "UPDATE tasks SET scheduled_start = ?, scheduled_end = ?, reschedule_count = reschedule_count + 1 WHERE id = ?",
            (start, end, task_id),
        )
        self.conn.commit()

    def delete_task(self, task_id: int) -> None:
        self.conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        self.conn.commit()

    # ---------- 固定日程 ----------
    def add_fixed_event(self, title: str, start: str, end: str, location: str = "") -> int:
        cur = self.conn.execute(
            "INSERT INTO fixed_events(title, start, end, location) VALUES (?, ?, ?, ?)",
            (title, start, end, location),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def list_fixed_events(self, day: str | None = None) -> list[dict]:
        if day:
            rows = self.conn.execute(
                "SELECT * FROM fixed_events WHERE start LIKE ? ORDER BY start ASC", (f"{day}%",)
            ).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM fixed_events ORDER BY start ASC").fetchall()
        return [dict(r) for r in rows]

    # ---------- 打卡 ----------
    def add_checkin(self, task_id: int | None, day: str, status: str, note: str = "") -> int:
        cur = self.conn.execute(
            "INSERT INTO checkins(task_id, date, status, note, created_at) VALUES (?, ?, ?, ?, ?)",
            (task_id, day, status, note, _now_iso()),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def list_checkins(self, day: str | None = None) -> list[dict]:
        if day:
            rows = self.conn.execute(
                "SELECT * FROM checkins WHERE date = ? ORDER BY created_at ASC", (day,)
            ).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM checkins ORDER BY created_at ASC").fetchall()
        return [dict(r) for r in rows]

    # ---------- 情绪 ----------
    def add_mood(
        self, day: str, time_str: str, text: str, label: str, confidence: float, source: str = "offline"
    ) -> int:
        cur = self.conn.execute(
            "INSERT INTO moods(date, time, text, label, confidence, source, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (day, time_str, text, label, confidence, source, _now_iso()),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def list_moods(self, day: str | None = None, days: int = 7) -> list[dict]:
        if day:
            rows = self.conn.execute(
                "SELECT * FROM moods WHERE date = ? ORDER BY time ASC", (day,)
            ).fetchall()
        else:
            start = (date.today() - timedelta(days=days - 1)).isoformat()
            rows = self.conn.execute(
                "SELECT * FROM moods WHERE date >= ? ORDER BY date ASC, time ASC", (start,)
            ).fetchall()
        return [dict(r) for r in rows]

    def update_mood_label(self, mood_id: int, new_label: str) -> str | None:
        """纠正情绪误判，并保留原始标签。返回原标签，记录不存在时返回 None。"""
        row = self.conn.execute("SELECT label FROM moods WHERE id = ?", (mood_id,)).fetchone()
        if row is None:
            return None
        old_label = row["label"]
        if old_label == new_label:
            return old_label
        self.conn.execute("UPDATE moods SET label = ? WHERE id = ?", (new_label, mood_id))
        self.conn.execute(
            "INSERT INTO mood_corrections(mood_id, old_label, new_label, created_at) VALUES (?, ?, ?, ?)",
            (mood_id, old_label, new_label, _now_iso()),
        )
        self.conn.commit()
        return old_label

    def list_mood_corrections(self, days: int = 30) -> list[dict]:
        start = (date.today() - timedelta(days=days - 1)).isoformat()
        rows = self.conn.execute(
            "SELECT * FROM mood_corrections WHERE date(created_at) >= ? ORDER BY id DESC",
            (start,),
        ).fetchall()
        return [dict(r) for r in rows]

    # ---------- 对话 ----------
    def add_chat(
        self,
        role: str,
        content: str,
        day: str | None = None,
        kind: str = "",
        image: str = "",
        source_text: str = "",
        reasoning: str = "",
    ) -> int:
        now = datetime.now()
        cur = self.conn.execute(
            "INSERT INTO chat_messages(day, ts, role, content, kind, image, source_text, reasoning) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                day or now.date().isoformat(),
                now.strftime("%Y-%m-%d %H:%M"),
                role,
                content,
                kind,
                image,
                source_text,
                reasoning,
            ),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def list_chat(self, limit: int = 100) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM chat_messages ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in reversed(rows)]

    def clear_chat(self) -> None:
        self.conn.execute("DELETE FROM chat_messages")
        self.conn.commit()

    # ---------- 日记 ----------
    def save_diary(self, day: str, content: str) -> None:
        self.conn.execute(
            "INSERT INTO diaries(date, content, created_at) VALUES (?, ?, ?) "
            "ON CONFLICT(date) DO UPDATE SET content = excluded.content, created_at = excluded.created_at",
            (day, content, _now_iso()),
        )
        self.conn.commit()

    def get_diary(self, day: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM diaries WHERE date = ?", (day,)).fetchone()
        return dict(row) if row else None

    def list_diaries(self, limit: int = 7) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM diaries ORDER BY date DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def update_diary(self, diary_id: int, content: str) -> None:
        """修改某一天的日记正文。"""
        self.conn.execute(
            "UPDATE diaries SET content = ? WHERE id = ?", (content, diary_id)
        )
        self.conn.commit()

    def delete_diary(self, diary_id: int) -> None:
        """删除一篇日记。"""
        self.conn.execute("DELETE FROM diaries WHERE id = ?", (diary_id,))
        self.conn.commit()

    # ---------- 长期记忆 ----------
    def set_memory(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO memories(key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (key, value, _now_iso()),
        )
        self.conn.commit()

    def get_memory(self, key: str, default: str = "") -> str:
        row = self.conn.execute("SELECT value FROM memories WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def all_memories(self) -> dict:
        return {r["key"]: r["value"] for r in self.conn.execute("SELECT * FROM memories").fetchall()}

    # ---------- 生活流水 ----------
    def add_life_log(
        self,
        day: str,
        time_str: str,
        category: str,
        content: str,
        amount: float | None = None,
        location: str = "",
        person: str = "",
        cause: str = "",
        process: str = "",
        result: str = "",
    ) -> int:
        cur = self.conn.execute(
            "INSERT INTO life_logs(date, time, category, content, amount, location, person, cause, process, result, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                day,
                time_str,
                category,
                content,
                amount,
                location,
                person,
                cause,
                process,
                result,
                _now_iso(),
            ),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def list_life_logs(self, day: str | None = None, days: int = 7) -> list[dict]:
        if day:
            rows = self.conn.execute(
                "SELECT * FROM life_logs WHERE date = ? ORDER BY time ASC, id ASC", (day,)
            ).fetchall()
        else:
            start = (date.today() - timedelta(days=days - 1)).isoformat()
            rows = self.conn.execute(
                "SELECT * FROM life_logs WHERE date >= ? ORDER BY date ASC, time ASC", (start,)
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_life_log(self, log_id: int) -> None:
        self.conn.execute("DELETE FROM life_logs WHERE id = ?", (log_id,))
        self.conn.commit()

    def get_life_stats(self, day: str) -> dict:
        logs = self.list_life_logs(day)
        wake = next((x["content"] for x in logs if x["category"] == "wake"), "")
        sleep = next((x["content"] for x in logs if x["category"] == "sleep"), "")
        meals = sum(1 for x in logs if x["category"] == "meal")
        spend = sum(float(x.get("amount") or 0) for x in logs)
        talks = sum(1 for x in logs if x["category"] == "talk")
        return {
            "wake": wake,
            "sleep": sleep,
            "meals": meals,
            "spend": spend,
            "talks": talks,
            "log_count": len(logs),
        }

    # ---------- 承诺 ----------
    def add_commitment(self, text: str, day: str = "") -> int:
        cur = self.conn.execute(
            "INSERT INTO commitments(text, date, status, created_at) VALUES (?, ?, 'open', ?)",
            (text, day, _now_iso()),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def list_commitments(self, status: str = "open") -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM commitments WHERE status = ? ORDER BY date ASC", (status,)
        ).fetchall()
        return [dict(r) for r in rows]

    def update_commitment_status(self, commitment_id: int, status: str) -> None:
        """把一条长期承诺标记为完成或重新打开。"""
        self.conn.execute(
            "UPDATE commitments SET status = ? WHERE id = ?", (status, commitment_id)
        )
        self.conn.commit()

    def delete_commitment(self, commitment_id: int) -> None:
        """删除一条长期承诺。"""
        self.conn.execute("DELETE FROM commitments WHERE id = ?", (commitment_id,))
        self.conn.commit()

    # ---------- 统计 ----------
    def get_weekly_stats(self, days: int = 7) -> dict:
        start = (date.today() - timedelta(days=days - 1)).isoformat()
        tasks = self.list_tasks()
        total = len(tasks)
        done = sum(1 for t in tasks if t["status"] == "done")
        pending = sum(1 for t in tasks if t["status"] == "pending")
        now_dt = datetime.now()
        overdue = 0
        for t in tasks:
            if t["status"] != "pending" or not t.get("deadline"):
                continue
            try:
                deadline_dt = datetime.fromisoformat(t["deadline"])
            except ValueError:
                continue
            if deadline_dt < now_dt:
                overdue += 1
        moods = [dict(r) for r in self.conn.execute(
            "SELECT * FROM moods WHERE date >= ? ORDER BY date ASC", (start,)
        ).fetchall()]
        mood_counts: dict[str, int] = {}
        for m in moods:
            mood_counts[m["label"]] = mood_counts.get(m["label"], 0) + 1
        checkins = self.conn.execute(
            "SELECT COUNT(*) AS c FROM checkins WHERE date >= ?", (start,)
        ).fetchone()["c"]
        reschedules = sum(int(t.get("reschedule_count") or 0) for t in tasks)
        return {
            "days": days,
            "total_tasks": total,
            "done_tasks": done,
            "pending_tasks": pending,
            "overdue_tasks": overdue,
            "completion_rate": (done / total) if total else 0.0,
            "mood_counts": mood_counts,
            "mood_total": len(moods),
            "checkins": checkins,
            "reschedules": reschedules,
        }

    def export_dict(self) -> dict:
        return {
            "tasks": self.list_tasks(),
            "fixed_events": self.list_fixed_events(),
            "checkins": self.list_checkins(),
            "moods": self.list_moods(days=3650),
            "life_logs": self.list_life_logs(days=3650),
            "diaries": self.list_diaries(limit=1000),
            "memories": self.all_memories(),
            "commitments": self.list_commitments(status="open"),
        }

    def export_json(self) -> str:
        return json.dumps(self.export_dict(), ensure_ascii=False, indent=2)

    def import_dict(self, payload: dict, replace: bool = True) -> dict:
        """把另一台设备导出的 JSON 写进当前账号，用于手机与电脑之间搬数据。

        replace=True 时先清空当前账号的业务数据（账号本身保留）。
        返回每张表实际写入的条数。
        """
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        today = date.today().isoformat()
        if replace:
            self.clear_all()

        schema = {
            "tasks": (
                ["title", "duration_min", "deadline", "priority", "category", "status",
                 "scheduled_start", "scheduled_end", "reschedule_count", "created_at"],
                {"title": "未命名任务", "duration_min": 30, "priority": 2,
                 "status": "pending", "category": "", "reschedule_count": 0,
                 "created_at": now},
            ),
            "fixed_events": (
                ["title", "start", "end", "location"],
                {"title": "固定日程", "start": "09:00", "end": "10:00", "location": ""},
            ),
            "checkins": (
                ["task_id", "date", "status", "note", "created_at"],
                {"date": today, "status": "done", "note": "", "created_at": now},
            ),
            "moods": (
                ["date", "time", "text", "label", "confidence", "source", "created_at"],
                {"date": today, "time": "00:00", "text": "", "label": "平静",
                 "confidence": 0.5, "source": "offline", "created_at": now},
            ),
            "life_logs": (
                ["date", "time", "category", "content", "amount", "location", "person",
                 "cause", "process", "result", "created_at"],
                {"date": today, "time": "00:00", "category": "note", "content": "",
                 "created_at": now},
            ),
            "diaries": (
                ["date", "content", "created_at"],
                {"date": today, "content": "", "created_at": now},
            ),
            "commitments": (
                ["text", "date", "status", "created_at"],
                {"text": "", "date": "", "status": "open", "created_at": now},
            ),
        }

        counts: dict[str, int] = {}
        for table, (cols, defaults) in schema.items():
            written = 0
            for row in payload.get(table) or []:
                values = [row.get(c, defaults.get(c)) for c in cols]
                try:
                    self.conn.execute(
                        f"INSERT INTO {table} ({','.join(cols)}) "
                        f"VALUES ({','.join('?' * len(cols))})",
                        values,
                    )
                    written += 1
                except sqlite3.Error:
                    continue
            counts[table] = written

        memories = payload.get("memories") or {}
        for key, value in memories.items():
            self.set_memory(key, "" if value is None else str(value))
        counts["memories"] = len(memories)
        self.conn.commit()
        return counts

    def close(self) -> None:
        self.conn.close()
