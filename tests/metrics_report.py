"""打印某个用户数据库的量化指标。用法：python tests/metrics_report.py [数据库路径] [日期]"""

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent.db import Database
from agent.metrics import build_report


def latest_user_db() -> str | None:
    files = sorted((ROOT / "data" / "users").glob("user_*.db"), key=lambda p: p.stat().st_mtime)
    return str(files[-1]) if files else None


def main() -> int:
    db_path = sys.argv[1] if len(sys.argv) > 1 else latest_user_db()
    if not db_path or not Path(db_path).exists():
        print("没有找到用户数据库。请先在应用里注册并记录数据，或传入数据库路径。")
        print("用法：python tests/metrics_report.py data/users/user_1.db 2026-12-03")
        return 1
    day = sys.argv[2] if len(sys.argv) > 2 else date.today().isoformat()
    db = Database(db_path)
    try:
        report = build_report(db, day)
    finally:
        db.close()

    completion = report["completion"]
    scheduling = report["scheduling"]
    life = report["life_logs"]
    print(f"数据库：{db_path}")
    print(f"统计日期：{day}（近 {report['days']} 天）")
    print()
    print("| 指标 | 数值 | 样本 |")
    print("|---|---|---|")
    print(f"| 任务完成率 | {completion['rate']:.1%} | {completion['done']} / {completion['total']} |")
    print(
        f"| 冲突重排成功率 | {scheduling['rate']:.1%} | "
        f"{scheduling['scheduled']} / {scheduling['total']} |"
    )
    print(
        f"| 生活流水完整率 | {life['rate']:.1%} | "
        f"{life['complete_days']} / {life['days']} 天 |"
    )
    print(f"| 情绪记录数 | {report['mood_total']} 条 | {report['mood_counts']} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
