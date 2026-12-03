import os

import requests


class LLMClient:
    """可选的大模型适配层。没有 Key 时完全离线，不影响主流程。"""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ):
        self.api_key = (api_key or os.getenv("DEEPSEEK_API_KEY", "")).strip()
        self.model = model or os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        self.base_url = base_url or os.getenv(
            "DEEPSEEK_BASE_URL", "https://api.deepseek.com/chat/completions"
        )
        self.last_error = ""

    @classmethod
    def from_env(cls) -> "LLMClient":
        return cls()

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def chat(self, messages: list[dict], temperature: float = 0.6, timeout: int = 30) -> str | None:
        if not self.available:
            return None
        try:
            resp = requests.post(
                self.base_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": messages,
                    "temperature": temperature,
                },
                timeout=timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            self.last_error = ""
            return data["choices"][0]["message"]["content"].strip()
        except Exception as exc:  # 网络/额度/格式问题都降级到规则
            self.last_error = f"{type(exc).__name__}: {exc}"
            return None

    def polish_diary(self, draft: str) -> str | None:
        if not self.available:
            return None
        system = (
            "你是一个温和、克制的日程陪伴助手。请只对给定的日记草稿做语言润色，"
            "不得新增任何事实、任务、情绪、时间点或金额，不得做心理诊断，不得夸大。"
            "保留第一人称，控制在原文 1.2 倍长度以内。"
        )
        return self.chat([
            {"role": "system", "content": system},
            {"role": "user", "content": f"请润色下面这篇日记，只改表达，不加事实：\n\n{draft}"},
        ], temperature=0.4)

    def empathy_reply(self, text: str, label_zh: str, style: str = "温和") -> str | None:
        if not self.available:
            return None
        system = (
            "你是一个温和、克制、有边界感的日程陪伴助手。你不是心理医生，不能做诊断，"
            "不能替代专业帮助。请先具体地复述你听到的情绪，再给一个很小的下一步；"
            "不要空泛地说“加油”，不要说“你应该”，不要制造羞耻感。"
            f"当前用户的激励风格偏好是：{style}。如果偏好是“督促”，可以更直接，但不能羞辱；"
            "如果偏好是“温和”，先接住情绪再谈行动。回答不超过 140 个汉字。"
        )
        return self.chat([
            {"role": "system", "content": system},
            {"role": "user", "content": f"用户说：{text}\n系统识别的情绪是：{label_zh}。请回应。"},
        ], temperature=0.7)

    def weekly_review_advice(self, summary: str) -> str | None:
        if not self.available:
            return None
        system = (
            "你是日程复盘助手。请根据给定的统计摘要，给出 3 条具体、可执行、不羞辱用户的建议。"
            "不得新增统计里没有的事实，不得做心理诊断。总字数不超过 180 字。"
        )
        return self.chat([
            {"role": "system", "content": system},
            {"role": "user", "content": summary},
        ], temperature=0.5)
