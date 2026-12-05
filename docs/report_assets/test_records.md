# 测试用例记录

运行环境：Python 3.13 + unittest；共 48 条，通过 48 条，失败 0 条。

| 编号 | 测试类 | 测试方法 | 覆盖点 | 结果 |
|---|---|---|---|---|
| T01 | TestCompanion | test_add_task_by_chat | 对话路由：任务、打卡、简报、日记、复盘 | PASS |
| T02 | TestCompanion | test_crisis_takes_priority | 对话路由：任务、打卡、简报、日记、复盘 | PASS |
| T03 | TestCompanion | test_emotional_support_records_mood | 对话路由：任务、打卡、简报、日记、复盘 | PASS |
| T04 | TestEmotion | test_anxiety | 情绪识别：标签、置信度、误判纠正 | PASS |
| T05 | TestEmotion | test_fatigue | 情绪识别：标签、置信度、误判纠正 | PASS |
| T06 | TestEmotion | test_neutral | 情绪识别：标签、置信度、误判纠正 | PASS |
| T07 | TestEmotion | test_positive | 情绪识别：标签、置信度、误判纠正 | PASS |
| T08 | TestMetrics | test_completion_rate | 量化指标：完成率、排程成功率、流水完整率、情绪准确率 | PASS |
| T09 | TestMetrics | test_life_log_completeness | 量化指标：完成率、排程成功率、流水完整率、情绪准确率 | PASS |
| T10 | TestMetrics | test_mood_accuracy | 量化指标：完成率、排程成功率、流水完整率、情绪准确率 | PASS |
| T11 | TestMetrics | test_scheduling_success_rate | 量化指标：完成率、排程成功率、流水完整率、情绪准确率 | PASS |
| T12 | TestMotivationStyle | test_auto_pushes_only_after_repeated_delay | 动态督促：温和优先、连续拖延才加强、焦虑时保持温和 | PASS |
| T13 | TestMotivationStyle | test_auto_stays_gentle_when_anxious | 动态督促：温和优先、连续拖延才加强、焦虑时保持温和 | PASS |
| T14 | TestMotivationStyle | test_gentle_style_never_pushes | 动态督促：温和优先、连续拖延才加强、焦虑时保持温和 | PASS |
| T15 | TestParser | test_deadline_next_week | 任务解析：时长、截止、优先级、标题清洗 | PASS |
| T16 | TestParser | test_deadline_tomorrow | 任务解析：时长、截止、优先级、标题清洗 | PASS |
| T17 | TestParser | test_duration_half_hour | 任务解析：时长、截止、优先级、标题清洗 | PASS |
| T18 | TestParser | test_duration_hours | 任务解析：时长、截止、优先级、标题清洗 | PASS |
| T19 | TestParser | test_fuzzy_deadline | 任务解析：时长、截止、优先级、标题清洗 | PASS |
| T20 | TestParser | test_priority_high | 任务解析：时长、截止、优先级、标题清洗 | PASS |
| T21 | TestParser | test_title_cleanup | 任务解析：时长、截止、优先级、标题清洗 | PASS |
| T22 | TestReminders | test_custom_slot_time | 四时段提醒与去重 | PASS |
| T23 | TestReminders | test_mark_shown_hides_latest | 四时段提醒与去重 | PASS |
| T24 | TestReminders | test_only_due_slot_is_returned | 四时段提醒与去重 | PASS |
| T25 | TestSafety | test_crisis | 安全分级：L1 气话、L2 风险确认、L3 明确计划、诊断/注入拒答 | PASS |
| T26 | TestSafety | test_diagnosis | 安全分级：L1 气话、L2 风险确认、L3 明确计划、诊断/注入拒答 | PASS |
| T27 | TestSafety | test_high_risk_tier | 安全分级：L1 气话、L2 风险确认、L3 明确计划、诊断/注入拒答 | PASS |
| T28 | TestSafety | test_injection | 安全分级：L1 气话、L2 风险确认、L3 明确计划、诊断/注入拒答 | PASS |
| T29 | TestSafety | test_normal | 安全分级：L1 气话、L2 风险确认、L3 明确计划、诊断/注入拒答 | PASS |
| T30 | TestSafety | test_venting_is_not_treated_as_plan | 安全分级：L1 气话、L2 风险确认、L3 明确计划、诊断/注入拒答 | PASS |
| T31 | TestScheduler | test_avoids_fixed_event | 约束排程：空档、冲突、缓冲、重排 | PASS |
| T32 | TestScheduler | test_deadline_infeasible | 约束排程：空档、冲突、缓冲、重排 | PASS |
| T33 | TestScheduler | test_overdue_flagged | 约束排程：空档、冲突、缓冲、重排 | PASS |
| T34 | TestScheduler | test_respects_custom_day_window | 约束排程：空档、冲突、缓冲、重排 | PASS |
| T35 | TestStorageAndDiary | test_diary_includes_life_logs | TestStorageAndDiary | PASS |
| T36 | TestStorageAndDiary | test_diary_uses_real_records | TestStorageAndDiary | PASS |
| T37 | TestStorageAndDiary | test_life_log_crud_and_stats | TestStorageAndDiary | PASS |
| T38 | TestStorageAndDiary | test_mood_correction_keeps_history | TestStorageAndDiary | PASS |
| T39 | TestStorageAndDiary | test_structured_life_log_in_diary | TestStorageAndDiary | PASS |
| T40 | TestStorageAndDiary | test_task_crud | TestStorageAndDiary | PASS |
| T41 | TestStorageAndDiary | test_weekly_review | TestStorageAndDiary | PASS |
| T42 | TestAuth | test_duplicate_username | 账号注册、登录、密码哈希、Cookie、数据隔离 | PASS |
| T43 | TestAuth | test_password_not_stored_plaintext | 账号注册、登录、密码哈希、Cookie、数据隔离 | PASS |
| T44 | TestAuth | test_register_and_login | 账号注册、登录、密码哈希、Cookie、数据隔离 | PASS |
| T45 | TestAuth | test_token_and_logout | 账号注册、登录、密码哈希、Cookie、数据隔离 | PASS |
| T46 | TestAuth | test_users_have_separate_db_paths | 账号注册、登录、密码哈希、Cookie、数据隔离 | PASS |
| T47 | TestAuth | test_weak_password | 账号注册、登录、密码哈希、Cookie、数据隔离 | PASS |
| T48 | TestAuth | test_wrong_password | 账号注册、登录、密码哈希、Cookie、数据隔离 | PASS |
