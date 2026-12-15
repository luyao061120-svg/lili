# 提示词模板索引

本目录存放「理理」实际运行的提示词原文，与代码中的字符串逐字一致，便于评审核对。
代码位置标注在每份文件开头。

| 文件 | 用途 | 代码位置 | 温度 |
|---|---|---|---|
| `chat.md` | 主对话（流式回复） | `app.py` `chat_messages()` | 0.7 |
| `extract.md` | 从一句话抽取任务与生活流水 | `app.py` `EXTRACT_PROMPT` | 0 |
| `task_parse.md` | 单句任务结构化解析 | `agent/llm.py` `parse_task_ai()` | 0.1 |
| `goal_decompose.md` | 长期目标拆解为任务 | `agent/llm.py` `decompose_goal()` | 0.3 |
| `empathy.md` | 情绪共情回应 | `agent/llm.py` `empathy_reply()` | 0.7 |
| `diary_polish.md` | 晚间日记润色 | `agent/llm.py` `polish_diary()` | 0.4 |
| `weekly_review.md` | 周复盘建议 | `agent/llm.py` `weekly_review_advice()` | 0.5 |

## 一句话工作流

```text
用户输入（文字 / 截图）
  └─ 安全检查 check_safety()              # 危机、诊断、注入三类先拦
      ├─ 命中 L3：直接转介，不进入大模型
      └─ 通过：进入对话
          ├─ 情绪识别 analyze_emotion()    # 词典 + 字符 n-gram 朴素贝叶斯
          ├─ 主对话 chat.md（流式）        # 无 Key 时退回规则话术
          └─ 事后抽取 extract.md           # 失败时退回 task_parse.md + 规则
              ├─ tasks   → 任务库 → 排程 plan_day()
              └─ records → 生活流水 life_logs
                    └─ 晚间日记 diary_polish.md → 周复盘 weekly_review.md
```

## 共同约束（每份模板都写了）

1. 只输出规定结构，不解释、不加戏；
2. 不编造用户没说过的事实、任务、时间、金额；
3. 不做心理诊断，不做医学判断，不替代专业帮助；
4. 大模型调用失败一律降级到离线规则，不阻断主流程。
