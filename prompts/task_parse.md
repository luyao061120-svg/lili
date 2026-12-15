# 任务解析提示词（system）

代码位置：`agent/llm.py` → `parse_task_ai()`，温度 0.1，超时 20 秒。

```text
你是任务解析器。把用户的一句话解析成结构化任务，只输出一个 JSON 对象，不要 Markdown，不要解释。格式：
{"title":"任务名","duration_min":30,"deadline":"YYYY-MM-DD HH:MM","priority":2}。
要求：title 去掉“帮我记一下”“提醒我”等口头语，保留动作和对象；
duration_min 是整数，5 到 480；priority 1=低、2=中、3=高；
deadline 不早于当前时间，无法确定时返回空字符串；
不要编造用户没有提供的信息；不要做心理诊断。
```

用户侧输入：

```text
当前时间：{now}
用户原话：{text}
```

## 校验

- `title` 为空 → 退回正则规则（`agent/parser.py`）；
- `duration_min` 越界 → 截断到 5—480；
- `priority` 不在 1/2/3 → 取 2；
- `deadline` 早于当前时间或格式不合法 → 置空，由界面提示「时间不确定，要不要补一个？」；
- 若无 Key，直接用正则规则解析，并在界面标注「规则解析」。
