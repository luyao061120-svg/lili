"""情绪分类准确率评测。用法：python tests/eval_emotion.py [标注集.jsonl]

标注集每行一个 JSON：{"text": "一句话", "label": "anxiety"}。
label 取值：positive / anxiety / sadness / anger / fatigue / neutral。
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent.config import EMOTION_LABELS
from agent.emotion import analyze_emotion
from agent.metrics import mood_accuracy


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "tests" / "emotion_eval_set.jsonl"
    if not path.exists():
        print(f"没有找到标注集：{path}")
        print("请按每行 {\"text\": \"...\", \"label\": \"anxiety\"} 的格式准备至少 100 条人工标注句子。")
        print("可参考 tests/emotion_eval_set.example.jsonl。")
        return 1

    labels, predictions, bad_lines = [], [], 0
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            item = json.loads(line)
            text, label = item["text"], item["label"]
        except (json.JSONDecodeError, KeyError):
            bad_lines += 1
            continue
        if label not in EMOTION_LABELS:
            bad_lines += 1
            continue
        labels.append(label)
        predictions.append(analyze_emotion(text).label)

    result = mood_accuracy(labels, predictions)
    print(f"标注集：{path}")
    print(f"有效样本：{result['total']} 条；跳过异常行：{bad_lines} 条")
    print(f"情绪分类准确率：{result['accuracy']:.1%}（{result['correct']} / {result['total']}）")
    print()
    print("混淆情况（真实标签 → 预测标签）：")
    for gold, preds in sorted(result["confusion"].items()):
        detail = "、".join(f"{EMOTION_LABELS.get(k, k)} {v}" for k, v in sorted(preds.items()))
        print(f"- {EMOTION_LABELS.get(gold, gold)}：{detail}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
