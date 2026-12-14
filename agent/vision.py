# -*- coding: utf-8 -*-
"""图片理解适配层：把聊天截图里的文字读出来，交给后续的规则/大模型解析。

只支持兼容 OpenAI 多模态格式的接口，默认接智谱 GLM-4V-Flash（有免费额度）。
没有配置 Key 时完全离线，调用方需要自己处理 None。
"""
import base64
import os

import requests

DEFAULT_BASE_URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
DEFAULT_MODEL = "glm-4v-flash"

PROMPT = (
    "这是一张聊天截图或生活截图。请只做两件事："
    "1) 逐条抄写图中出现的文字（保留时间、人名、金额、地点）；"
    "2) 用一句话说明这张图大概在讲什么。"
    "不要推测图里没有的信息，不要评论。输出纯文本。"
)


class VisionClient:
    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ):
        self.api_key = (
            api_key
            or os.getenv("VISION_API_KEY", "")
            or os.getenv("GLM_API_KEY", "")
        ).strip()
        self.model = model or os.getenv("VISION_MODEL", "") or DEFAULT_MODEL
        self.base_url = base_url or os.getenv("VISION_BASE_URL", "") or DEFAULT_BASE_URL
        self.last_error = ""

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def describe(self, image_bytes: bytes, mime: str = "image/jpeg", timeout: int = 60) -> str | None:
        if not self.available or not image_bytes:
            return None
        b64 = base64.b64encode(image_bytes).decode("ascii")
        try:
            resp = requests.post(
                self.base_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                                {"type": "text", "text": PROMPT},
                            ],
                        }
                    ],
                    "temperature": 0.1,
                },
                timeout=timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            self.last_error = ""
            return data["choices"][0]["message"]["content"].strip()
        except Exception as exc:  # 网络/额度/格式问题都降级
            self.last_error = f"{type(exc).__name__}: {exc}"
            return None
