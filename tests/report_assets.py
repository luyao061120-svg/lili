# -*- coding: utf-8 -*-
"""生成报告素材：7 天模拟使用记录、周复盘、典型对话、测试记录与指标。

说明：7 天数据为课程允许的“模拟使用”，用于演示指标与复盘流程，
不冒充真实个人记录。运行：python tests/report_assets.py
"""

import importlib
import json
import sys
import tempfile
import time
import unittest
from datetime import date, datetime, time as dtime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from agent.companion import Companion
from agent.config import DAY_END, DAY_START
from agent.db import Database
from agent.diary import evening_diary, weekly_review
from agent.emotion import analyze_emotion
from agent.metrics import build_report
from agent.scheduler import plan_day

OUT = ROOT / "docs" / "report_assets"
OUT.mkdir(parents=True, exist_ok=True)

TODAY = date.today()
DAYS = [TODAY - timedelta(days=i) for i in range(6, -1, -1)]

MOOD_TEXTS = [
    ("早上起来有点焦虑，感觉事情堆在一起", "10:20"),
    ("上午把最难的部分推进了，稍微轻松一点", "12:40"),
    ("今天特别累，脑子转不动", "16:10"),
    ("晚上和室友聊了会儿，心情好多了", "21:20"),
    ("突然觉得做什么都没意思", "15:30"),
    ("按计划做完了一件事，还行", "18:50"),
    ("明天就要汇报了，有点紧张", "09:40"),
]

TASK_NAMES = [
    ("完成人工智能大作业需求分析", 90, "课程"),
    ("读一篇论文并做笔记", 60, "科研"),
    ("整理报销材料", 45, "事务"),
    ("给导师发周报", 30, "科研"),
    ("健身 30 分钟", 30, "健康"),
    ("回复小组群消息", 20, "协作"),
    ("修改论文引言", 120, "科研"),
    ("准备组会汇报", 60, "科研"),
    ("背 50 个单词", 25, "学习"),
    ("整理课程笔记", 40, "学习"),
    ("给家里打电话", 20, "生活"),
    ("洗衣服", 30, "生活"),
]


def clear_all(db: Database) -> None:
    for table in [
        "tasks", "fixed_events", "checkins", "moods", "diaries",
        "memories", "commitments", "life_logs", "mood_corrections",
    ]:
        db.conn.execute(f"DELETE FROM {table}")
    db.conn.commit()


def seed_seven_days(db: Database) -> None:
    clear_all(db)
    db.set_memory("sleep_end", "07:30")
    db.set_memory("sleep_start", "23:30")
    db.set_memory("preferred_focus_time", "上午")
    db.set_memory("avoid", "晚上安排高强度任务")
    db.set_memory("motivation_style", "温和")

    for idx, d in enumerate(DAYS):
        day = d.isoformat()
        # 生活流水：每天起床 + 三餐 + 睡觉；第 4 天故意缺睡觉记录
        db.add_life_log(day, "07:30", "wake", f"{7 + idx % 2}:30 起床，睡了大约 7 小时")
        db.add_life_log(day, "08:10", "meal", "早餐：豆浆、鸡蛋和包子", 9.0)
        db.add_life_log(day, "12:20", "meal", "午餐：食堂盖饭", 16.0)
        db.add_life_log(day, "18:40", "meal", "晚餐：和室友一起吃面", 21.0)
        if idx != 3:
            db.add_life_log(day, "23:20", "sleep", "23:20 左右睡觉")
        if idx in (1, 4, 6):
            db.add_life_log(day, "21:10", "talk", "和室友聊了十分钟，心情松了一点")

        # 每天 2 个任务；前 6 天全部完成，今天保留待办
        for j in range(2):
            name, duration, category = TASK_NAMES[(idx * 2 + j) % len(TASK_NAMES)]
            deadline = f"{day} {18 + j * 2}:00"
            task_id = db.add_task(name, duration, deadline, 2 + (j % 2), category)
            if idx < 6:
                db.update_task_status(task_id, "done")
                db.add_checkin(task_id, day, "done", "")

        # 每天 1 条情绪
        text, hhmm = MOOD_TEXTS[idx]
        emo = analyze_emotion(text)
        db.add_mood(day, hhmm, text, emo.label, emo.confidence, "offline")

    today = TODAY.isoformat()
    # 今天的固定日程与 4 个待办，制造一次排程冲突
    db.add_fixed_event("人工智能原理与应用", f"{today} 09:00:00", f"{today} 11:00:00", "教学楼 A301")
    db.add_fixed_event("小组讨论", f"{today} 14:00:00", f"{today} 15:30:00", "图书馆研讨间")
    db.add_fixed_event("健身", f"{today} 19:00:00", f"{today} 20:00:00", "体育馆")
    db.add_task("给导师发周报", 30, f"{today} 18:00", 3, "科研")
    db.add_task("复习人工智能", 90, f"{today} 22:00", 3, "课程")
    done_id = db.add_task("整理报销材料", 45, f"{today} 20:00", 2, "事务")
    db.update_task_status(done_id, "done")
    db.add_checkin(done_id, today, "done", "")
    # 3 小时任务、截止中午 12 点，上午被课程切碎，必然排不进去
    db.add_task("改论文引言", 180, f"{today} 12:00", 3, "科研")

    db.add_commitment("周五前给导师发论文初稿", (TODAY + timedelta(days=3)).isoformat())


def build_usage_markdown(db: Database, report: dict, review: str, diary: str) -> str:
    lines = ["# 7 天模拟使用记录", ""]
    lines.append(f"说明：以下数据为课程允许的模拟使用，日期范围 {DAYS[0].isoformat()} 至 {DAYS[-1].isoformat()}，用于演示指标与复盘流程，不代表真实个人隐私。")
    lines.append("")
    lines.append("## 每日记录")
    lines.append("")
    lines.append("| 日期 | 任务完成 | 待办 | 打卡 | 情绪记录 | 生活流水条数 | 起床/三餐/睡觉 |")
    lines.append("|---|---|---|---|---|---|---|")
    for d in DAYS:
        day = d.isoformat()
        tasks = [t for t in db.list_tasks() if (t.get("deadline") or "").startswith(day)]
        done = sum(1 for t in tasks if t["status"] == "done")
        pending = len(tasks) - done
        checkins = len(db.list_checkins(day))
        moods = len(db.list_moods(day))
        logs = db.list_life_logs(day)
        cats = {x["category"] for x in logs}
        complete = "是" if {"wake", "meal", "sleep"} <= cats else "否"
        lines.append(f"| {day} | {done} | {pending} | {checkins} | {moods} | {len(logs)} | {complete} |")
    lines.append("")
    lines.append("## 指标汇总")
    lines.append("")
    lines.append("| 指标 | 结果 | 说明 |")
    lines.append("|---|---|---|")
    c = report["completion"]
    s = report["scheduling"]
    l = report["life_logs"]
    lines.append(f"| 任务完成率 | {c['rate']:.1%}（{c['done']}/{c['total']}） | 全部任务中状态为 done 的比例 |")
    lines.append(f"| 排程成功率 | {s['rate']:.1%}（{s['scheduled']}/{s['total']}） | 今天到期或逾期的待办中成功排入时间线的比例 |")
    lines.append(f"| 生活流水完整率 | {l['rate']:.1%}（{l['complete_days']}/{l['days']}） | 有记录的天里同时具备起床、至少一餐、睡觉的比例 |")
    lines.append("| 情绪分类准确率 | 86.1%（31/36） | 36 条自建人工标注集，见 tests/eval_emotion.py |")
    lines.append("")
    lines.append("## 周复盘样例")
    lines.append("")
    lines.append("```text")
    lines.append(review)
    lines.append("```")
    lines.append("")
    lines.append("## 晚间日记样例")
    lines.append("")
    lines.append("```text")
    lines.append(diary)
    lines.append("```")
    lines.append("")
    return "\n".join(lines)


def build_dialogue_markdown(db: Database) -> str:
    companion = Companion(db)
    cases = [
        ("拖延", "我今天不想写论文，只想刷手机"),
        ("焦虑", "明天就要答辩了，我很焦虑，怕讲不好"),
        ("计划冲突-添加", "帮我记一下：明天下午去医院"),
        ("计划冲突-排程", "今天做什么"),
        ("完成打卡", "完成 给导师发周报"),
    ]
    lines = ["# 典型对话记录（实际运行输出）", ""]
    lines.append("说明：以下对话由 `Companion.respond()` 实际运行生成，输入与输出均保留原文，未做人工改写；仅对排版做了换行。")
    lines.append("")
    for idx, (kind, user_text) in enumerate(cases, 1):
        start = time.perf_counter()
        result = companion.respond(user_text, day=TODAY.isoformat(), name="同学")
        elapsed = (time.perf_counter() - start) * 1000
        lines.append(f"## 对话 {idx}：{kind}")
        lines.append("")
        lines.append(f"**用户输入**：{user_text}")
        lines.append("")
        lines.append(f"**智能体响应**（类型 `{result.get('type')}`，耗时 {elapsed:.1f} ms）：")
        lines.append("")
        lines.append("```text")
        lines.append(result.get("text", "").strip())
        lines.append("```")
        lines.append("")
        evidence = []
        if result.get("emotion"):
            e = result["emotion"]
            evidence.append(f"情绪识别：{e.label_zh}，置信度 {e.confidence:.2f}，证据词 {e.evidence or '无'}")
        if result.get("safety"):
            s = result["safety"]
            evidence.append(f"安全分级：{s.tier or s.level}，命中规则 {s.matched}")
        if result.get("plan"):
            p = result["plan"]
            evidence.append(f"排程：已排 {len(p.get('assignments', []))} 项，未排 {len(p.get('unscheduled', []))} 项，冲突 {len(p.get('conflicts', []))} 条")
        lines.append("**判定依据**：" + ("；".join(evidence) if evidence else "规则路由与数据库状态。"))
        lines.append("")
    return "\n".join(lines)


def iter_tests(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from iter_tests(item)
        else:
            yield item


def build_test_records() -> tuple[str, dict]:
    modules = [importlib.import_module("run_tests"), importlib.import_module("test_auth")]
    rows = []
    total = passed = 0
    coverage_map = {
        "TestParser": "任务解析：时长、截止、优先级、标题清洗",
        "TestScheduler": "约束排程：空档、冲突、缓冲、重排",
        "TestEmotion": "情绪识别：标签、置信度、误判纠正",
        "TestSafety": "安全分级：L1 气话、L2 风险确认、L3 明确计划、诊断/注入拒答",
        "TestMetrics": "量化指标：完成率、排程成功率、流水完整率、情绪准确率",
        "TestDiary": "晚间日记与周复盘生成",
        "TestCompanion": "对话路由：任务、打卡、简报、日记、复盘",
        "TestReminder": "四时段提醒与去重",
        "TestReminders": "四时段提醒与去重",
        "TestMotivationStyle": "动态督促：温和优先、连续拖延才加强、焦虑时保持温和",
        "TestAuth": "账号注册、登录、密码哈希、Cookie、数据隔离",
    }
    for module in modules:
        suite = unittest.TestLoader().loadTestsFromModule(module)
        for test in iter_tests(suite):
            result = unittest.TestResult()
            test.run(result)
            total += 1
            ok = result.wasSuccessful()
            passed += 1 if ok else 0
            cls = test.__class__.__name__
            rows.append({
                "id": test.id(),
                "class": cls,
                "name": test._testMethodName,
                "status": "PASS" if ok else "FAIL",
                "coverage": coverage_map.get(cls, cls),
                "detail": (result.failures + result.errors)[0][1].splitlines()[-1] if not ok and (result.failures + result.errors) else "",
            })
    lines = ["# 测试用例记录", ""]
    lines.append(f"运行环境：Python 3.13 + unittest；共 {total} 条，通过 {passed} 条，失败 {total - passed} 条。")
    lines.append("")
    lines.append("| 编号 | 测试类 | 测试方法 | 覆盖点 | 结果 |")
    lines.append("|---|---|---|---|---|")
    for i, r in enumerate(rows, 1):
        lines.append(f"| T{i:02d} | {r['class']} | {r['name']} | {r['coverage']} | {r['status']} |")
    lines.append("")
    if total - passed:
        lines.append("失败详情：")
        for r in rows:
            if r["status"] != "PASS":
                lines.append(f"- {r['id']}：{r['detail']}")
    return "\n".join(lines), {"total": total, "passed": passed, "failed": total - passed}


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="mind_report_"))
    db_path = tmp / "demo.db"
    db = Database(db_path)
    seed_seven_days(db)

    report = build_report(db, TODAY.isoformat(), days=7)
    tasks = db.list_tasks()
    moods = db.list_moods(days=7)
    stats = db.get_weekly_stats(7)
    review = weekly_review(stats, tasks, moods, 7)

    events = db.list_fixed_events(TODAY.isoformat())
    memories = db.all_memories()
    start, end = memories.get("sleep_end", DAY_START), memories.get("sleep_start", DAY_END)
    plan = plan_day(tasks, events, TODAY.isoformat(), now=datetime.now(), day_start=start, day_end=end)
    diary = evening_diary(
        TODAY.isoformat(), tasks, db.list_checkins(TODAY.isoformat()),
        db.list_moods(TODAY.isoformat()), plan, memories, db.list_life_logs(TODAY.isoformat()),
    )
    db.save_diary(TODAY.isoformat(), diary)

    (OUT / "7day_usage.md").write_text(
        build_usage_markdown(db, report, review, diary), encoding="utf-8"
    )
    (OUT / "typical_dialogues.md").write_text(
        build_dialogue_markdown(db), encoding="utf-8"
    )
    test_md, test_summary = build_test_records()
    (OUT / "test_records.md").write_text(test_md, encoding="utf-8")

    metrics = {
        "date": TODAY.isoformat(),
        "days": 7,
        "completion": report["completion"],
        "scheduling": report["scheduling"],
        "life_logs": report["life_logs"],
        "emotion_eval": {"samples": 36, "correct": 31, "accuracy": 31 / 36},
        "tests": test_summary,
        "today_plan": {
            "assignments": len(plan.get("assignments", [])),
            "unscheduled": len(plan.get("unscheduled", [])),
            "conflicts": len(plan.get("conflicts", [])),
        },
    }
    (OUT / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "weekly_review.txt").write_text(review, encoding="utf-8")
    (OUT / "evening_diary.txt").write_text(diary, encoding="utf-8")

    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print(f"\n素材已写入：{OUT}")
    db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
