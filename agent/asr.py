"""语音转写：把手机或电脑麦克风录下的音频转成文字。

用智谱的语音识别接口（glm-asr-2512）。识别失败统一返回可读的中文原因，
由界面直接展示，避免"点了没反应"。
"""

import requests

ASR_URL = "https://open.bigmodel.cn/api/paas/v4/audio/transcriptions"
ASR_MODEL = "glm-asr-2512"


def transcribe(audio: bytes, api_key: str, timeout: int = 90) -> tuple[str, str]:
    """返回 (文字, 错误说明)。成功时错误说明为空串。"""
    if not api_key:
        return "", "语音输入需要先填一个智谱 Key（「我的 → 设置」里填，或让服务器配置）。"
    if not audio:
        return "", "没有录到声音，按住按钮说话再松开试试。"
    try:
        resp = requests.post(
            ASR_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            files={"file": ("voice.wav", audio, "audio/wav")},
            data={"model": ASR_MODEL},
            timeout=timeout,
        )
    except requests.Timeout:
        return "", "语音识别超时了，检查一下网络再试一次。"
    except requests.RequestException:
        return "", "连不上语音识别服务，检查网络后重试。"
    if resp.status_code == 429:
        return "", "语音识别的额度用完了，去智谱控制台看一下资源包。"
    if resp.status_code != 200:
        return "", f"语音识别失败了（HTTP {resp.status_code}），换一段再说一次。"
    try:
        text = (resp.json().get("text") or "").strip()
    except ValueError:
        return "", "语音识别的返回看不懂，请重试。"
    if not text:
        return "", "没听清，靠近一点再说一次。"
    return text, ""