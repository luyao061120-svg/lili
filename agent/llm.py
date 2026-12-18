import json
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
        self.api_key = (
            api_key
            or os.getenv("LLM_API_KEY", "")
            or os.getenv("DEEPSEEK_API_KEY", "")
        ).strip()
        self.model = (
            model
            or os.getenv("LLM_MODEL", "")
            or os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        )
        self.base_url = (
            base_url
            or os.getenv("LLM_BASE_URL", "")
            or os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/chat/completions")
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

    def chat_stream(self, messages: list[dict], temperature: float = 0.7, timeout: int = 60):
        """流式返回 (类型, 片段)：reasoning 是模型的思考内容，content 是正式回复。

        没接上模型或出错时什么都不产出，由调用方降级到规则回复。
        """
        if not self.available:
            return
        try:
            with requests.post(
                self.base_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": messages,
                    "temperature": temperature,
                    "stream": True,
                },
                timeout=timeout,
                stream=True,
            ) as resp:
                resp.raise_for_status()
                for raw in resp.iter_lines(decode_unicode=True):
                    if not raw or not raw.startswith("data:"):
                        continue
                    data = raw[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                        delta = chunk["choices"][0].get("delta", {})
                        reasoning = delta.get("reasoning_content") or ""
                        piece = delta.get("content") or ""
                    except Exception:
                        continue
                    if reasoning:
                        yield ("reasoning", reasoning)
                    if piece:
                        yield ("content", piece)
            self.last_error = ""
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"

    def decompose_goal(
        self, goal: str, deadline: str, daily_minutes: int, today: str
    ) -> str | None:
        if not self.available:
            return None
        system = (
            "你是目标拆解助手。请把用户的长期目标拆成可执行的里程碑和任务。"
            "只输出一个 JSON 对象，不要 Markdown，不要解释。格式："
            '{"milestones":["里程碑1","里程碑2"],'
            '"tasks":[{"title":"任务名","duration_min":60,'
            '"deadline":"YYYY-MM-DD","priority":1-3,"category":"分类"}]}。'
            "要求：任务 4 到 10 个；每个任务 10 到 240 分钟；"
            "deadline 必须不早于今天、不晚于目标截止日期；"
            "priority 只能是 1、2、3；任务要具体到能直接执行，不要写“努力完成”；"
            "不要做心理诊断，不要编造用户没有提供的信息。"
        )
        user = (
            f"今天：{today}\n目标：{goal}\n目标截止日期：{deadline}\n"
            f"每天可投入：{daily_minutes} 分钟。请拆解。"
        )
        return self.chat(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0.3,
            timeout=60,
        )

    def parse_task(self, text: str, now: str) -> str | None:
        if not self.available:
            return None
        system = (
            "你是任务解析器。把用户的一句话解析成结构化任务，只输出一个 JSON 对象，"
            "不要 Markdown，不要解释。格式："
            '{"title":"任务名","duration_min":30,'
            '"deadline":"YYYY-MM-DD HH:MM","priority":2}。'
            "要求：title 去掉“帮我记一下”“提醒我”等口头语，保留动作和对象；"
            "duration_min 是整数，5 到 480；priority 1=低、2=中、3=高；"
            "deadline 不早于当前时间，无法确定时返回空字符串；"
            "不要编造用户没有提供的信息；不要做心理诊断。"
        )
        user = f"当前时间：{now}\n用户原话：{text}"
        return self.chat(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0.1,
            timeout=20,
        )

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
