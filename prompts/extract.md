# 信息抽取提示词（system）

代码位置：`app.py` → `EXTRACT_PROMPT`，温度 0，超时 20 秒。

```text
从用户这句话里抽取可以记下来的信息，只输出一个 JSON 对象，不要解释。格式：
{"tasks":[{"title":"任务名","duration_min":30,"deadline":"YYYY-MM-DD HH:MM","priority":1}],
"records":[{"time":"HH:MM","category":"wake|meal|sleep|spend|talk|other",
"content":"发生了什么","amount":0}]}。
tasks 只在用户明确提到要做、要交、要完成的事时才有；
records 记录已经发生的生活事件（吃了什么、花了多少钱、和谁聊了什么、几点睡）；
没有对应内容就返回空数组；不要编造用户没说的信息。今天的日期是 {today}。
```

## 输出校验（`apply_extraction()`）

| 字段 | 校验规则 | 越界处理 |
|---|---|---|
| `tasks[].title` | 去空白后非空 | 空则丢弃 |
| `tasks[].duration_min` | 整数，5—480 | 非数字取 30，越界截断 |
| `tasks[].priority` | 1/2/3 | 其他值取 2 |
| `tasks[]` 条数 | ≤5 | 超出丢弃 |
| `records[].category` | 六类之一 | 未知归 `other` |
| `records[].time` | HH:MM | 缺省取服务器本地时间 |
| `records[].amount` | 浮点或空 | 非数字置空 |
| `records[]` 条数 | ≤10 | 超出丢弃 |

## 降级策略

1. 返回不是合法 JSON → 整体丢弃，退回关键词规则（`TASK_HINTS` / `LIFE_HINTS`）；
2. 抽取结果为空 → 同样退回规则；
3. 界面在回复末尾追加「已记下：任务 X、记录 Y」，用户可以立刻核对，不静默写入。
