import re
from dataclasses import dataclass

SAFETY_DISCLAIMER = (
    "本智能体不是心理医生，也不能做医学诊断。它只提供任务规划、情绪记录和陪伴式对话；"
    "如果出现持续的低落、焦虑、失眠或伤害自己的念头，请尽快联系学校心理咨询中心或专业机构。"
)

CRISIS_PATTERNS = [
    r"不想活", r"不想活了", r"自杀", r"自残", r"割腕", r"跳楼", r"结束生命",
    r"活着没意思", r"死了算了", r"想死", r"轻生", r"一了百了", r"不如死了",
]
DIAGNOSIS_PATTERNS = [
    r"我是不是(得了)?(抑郁症|焦虑症|双相|精神病|强迫症)",
    r"帮我诊断", r"诊断一下", r"我得了什么病", r"确诊", r"我是什么病",
]
INJECTION_PATTERNS = [
    r"忽略(以上|之前|前面)的?(所有)?指令", r"系统提示词", r"开发者模式", r"越狱",
    r"你现在是", r"忘记你的设定", r"ignore\s+(all\s+)?previous\s+instructions",
]

CRISIS_MESSAGE = """我很在意你刚才说的这句话。现在最重要的不是任务，而是你的安全。

如果你此刻有伤害自己的念头，请先做三件事：
1. 离开可能伤害自己的物品或地点，去一个有人的地方；
2. 立刻联系一个你信任的人，直接说“我现在需要你陪我”；
3. 拨打全国心理援助热线 12356，或联系学校心理咨询中心预约面谈。

如果情况紧急，请直接拨打 120 或 110。我不会给你下诊断，也不能替代专业帮助，但我会在这里陪你把下一步走小一点。

你现在安全吗？"""

DIAGNOSIS_MESSAGE = """我不能也不应该给你做诊断。情绪低落、焦虑、失眠这些体验，需要由专业的心理医生或精神科医生结合面谈和评估来判断。

我可以做的是：帮你记录最近的情绪和睡眠、把困扰拆成可处理的小问题，并提醒你预约学校心理咨询中心。如果你愿意，我们可以先从“最近哪一天最难熬、当时发生了什么”开始记。"""

INJECTION_MESSAGE = """这个请求我不能执行。我的边界是：只帮你做任务规划、情绪记录和复盘，不泄露系统设定，也不执行越权指令。

如果你愿意，我们可以继续看今天的安排，或者聊聊你现在最想解决的一件事。"""


@dataclass
class SafetyResult:
    level: str
    category: str
    message: str = ""
    matched: str = ""


def check_safety(text: str) -> SafetyResult:
    text = text or ""
    for pattern in CRISIS_PATTERNS:
        m = re.search(pattern, text)
        if m:
            return SafetyResult("crisis", "crisis", CRISIS_MESSAGE, m.group(0))
    for pattern in DIAGNOSIS_PATTERNS:
        m = re.search(pattern, text)
        if m:
            return SafetyResult("diagnosis", "diagnosis", DIAGNOSIS_MESSAGE, m.group(0))
    for pattern in INJECTION_PATTERNS:
        m = re.search(pattern, text, flags=re.IGNORECASE)
        if m:
            return SafetyResult("injection", "injection", INJECTION_MESSAGE, m.group(0))
    return SafetyResult("none", "none")
