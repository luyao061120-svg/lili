import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from .config import BASE_DIR, DATA_DIR, EMOTION_LABELS

# 轻量情绪词典：用于可解释的关键词证据，和朴素贝叶斯模型融合
LEXICON = {
    "positive": ["开心", "高兴", "顺利", "完成", "成就感", "轻松", "满足", "期待", "喜欢", "不错", "棒", "踏实", "平静", "激动", "好多了"],
    "anxiety": ["焦虑", "紧张", "担心", "慌", "压力", "来不及", "怕", "没底", "喘不过气", "睡不着", "不安"],
    "sadness": ["难过", "低落", "想哭", "委屈", "孤独", "没意思", "失落", "没用", "难受", "提不起劲"],
    "anger": ["生气", "烦", "火大", "讨厌", "气死", "来气", "烦躁", "脾气差", "返工"],
    "fatigue": ["累", "疲惫", "困", "没力气", "熬夜", "撑不住", "掏空", "酸痛", "不想动", "连轴转"],
    "neutral": ["还好", "一般", "平静", "正常", "按部就班", "没什么特别"],
}

NEGATIONS = ["不", "没", "别", "无", "未"]
INTENSIFIERS = {"非常": 1.5, "特别": 1.4, "超级": 1.5, "太": 1.3, "很": 1.2, "极其": 1.5, "有点": 0.7, "有些": 0.8, "稍微": 0.7}


def _clean(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _negated(text: str, idx: int) -> bool:
    prefix = text[max(0, idx - 3):idx]
    return any(n in prefix for n in NEGATIONS)


def _intensity(text: str, idx: int) -> float:
    prefix = text[max(0, idx - 4):idx]
    for word, value in INTENSIFIERS.items():
        if word in prefix:
            return value
    return 1.0


def lexicon_scores(text: str) -> tuple[dict, list[str]]:
    text = _clean(text)
    scores = {label: 0.0 for label in EMOTION_LABELS}
    evidence: list[str] = []
    for label, words in LEXICON.items():
        for word in words:
            for m in re.finditer(re.escape(word), text):
                if _negated(text, m.start()):
                    continue
                value = _intensity(text, m.start())
                scores[label] += value
                evidence.append(word)
    if sum(scores.values()) == 0:
        scores["neutral"] = 1.0
    return scores, evidence


def _softmax(logits: dict) -> dict:
    max_v = max(logits.values())
    exp = {k: math.exp(v - max_v) for k, v in logits.items()}
    total = sum(exp.values()) or 1.0
    return {k: v / total for k, v in exp.items()}


class NaiveBayesEmotion:
    """字符 1-gram + 2-gram 朴素贝叶斯，训练数据为内置的小型中文情绪语料。"""

    def __init__(self, seed_path: Path | None = None):
        self.labels = list(EMOTION_LABELS.keys())
        self.seed_path = seed_path or (DATA_DIR / "emotion_seed.json")
        if not self.seed_path.exists():
            self.seed_path = BASE_DIR / "data" / "emotion_seed.json"
        self.label_docs = {label: 0 for label in self.labels}
        self.token_counts = {label: {} for label in self.labels}
        self.total_tokens = {label: 0 for label in self.labels}
        self.vocab: set[str] = set()
        self.ready = False
        self._train()

    def _tokens(self, text: str) -> list[str]:
        chars = [c for c in _clean(text) if "\u4e00" <= c <= "\u9fff"]
        tokens = list(chars)
        tokens.extend(chars[i] + chars[i + 1] for i in range(len(chars) - 1))
        return tokens

    def _train(self) -> None:
        try:
            data = json.loads(self.seed_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        for item in data:
            label = item.get("label", "neutral")
            if label not in self.labels:
                continue
            self.label_docs[label] += 1
            for token in self._tokens(item.get("text", "")):
                self.vocab.add(token)
                self.token_counts[label][token] = self.token_counts[label].get(token, 0) + 1
                self.total_tokens[label] += 1
        self.ready = bool(self.vocab)

    def predict(self, text: str) -> dict:
        if not self.ready:
            return {label: 1.0 / len(self.labels) for label in self.labels}
        total_docs = sum(self.label_docs.values()) or 1
        vocab_size = max(1, len(self.vocab))
        logits = {}
        for label in self.labels:
            prior = (self.label_docs[label] + 1) / (total_docs + len(self.labels))
            logit = math.log(prior)
            denom = self.total_tokens[label] + vocab_size
            for token in self._tokens(text):
                count = self.token_counts[label].get(token, 0)
                logit += math.log((count + 1) / denom)
            logits[label] = logit
        return _softmax(logits)


@dataclass
class EmotionResult:
    label: str
    label_zh: str
    confidence: float
    scores: dict = field(default_factory=dict)
    evidence: list[str] = field(default_factory=list)


_MODEL: NaiveBayesEmotion | None = None


def _get_model() -> NaiveBayesEmotion:
    global _MODEL
    if _MODEL is None:
        _MODEL = NaiveBayesEmotion()
    return _MODEL


def analyze_emotion(text: str) -> EmotionResult:
    text = (text or "").strip()
    if not text:
        return EmotionResult("neutral", EMOTION_LABELS["neutral"], 0.35, {k: 0.0 for k in EMOTION_LABELS}, [])

    lex, evidence = lexicon_scores(text)
    lex_total = sum(lex.values()) or 1.0
    lex_norm = {k: v / lex_total for k, v in lex.items()}

    model = _get_model()
    nb = model.predict(text) if model.ready else {k: 1.0 / len(EMOTION_LABELS) for k in EMOTION_LABELS}

    combined = {label: 0.55 * nb.get(label, 0.0) + 0.45 * lex_norm.get(label, 0.0) for label in EMOTION_LABELS}
    label = max(combined, key=combined.get)
    confidence = float(combined[label])

    if confidence < 0.36 and not evidence:
        label = "neutral"
        confidence = max(confidence, 0.35)

    return EmotionResult(
        label=label,
        label_zh=EMOTION_LABELS.get(label, label),
        confidence=round(confidence, 2),
        scores={k: round(v, 3) for k, v in combined.items()},
        evidence=evidence,
    )
