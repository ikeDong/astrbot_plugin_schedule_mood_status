# astrbot_plugin_schedule_mood_status

根据日程自动切换 QQ 心情状态的 AstrBot 插件。

本插件会读取日程插件生成的每日程，在指定时间规划当天所有心情状态切换任务。到达每个日程时段开始时间后，插件会调用 AstrBot 已连接的 OneBot 客户端执行 `set_online_status`，让 QQ 心情状态与当前日程保持一致。

## 依赖

必须配合以下日程插件使用：

https://github.com/muyouzhi6/astrbot_plugin_life_scheduler

该插件负责每天生成日程，本插件负责读取它生成的 `schedule_data.json` 并安排心情状态定时切换。

## 重要要求

日程中的每一段都需要写明心情状态，否则插件只能使用兜底匹配逻辑。

推荐格式：

```text
09:00 - 10:00 逛街，看看街边小店。【心情状态：悠哉哉】
10:00 - 11:00 回家处理工作消息。【心情状态：搬砖中】
12:00 - 13:00 吃饭休息，刷会儿手机。【心情状态：摸鱼中】
23:00 - 00:00 关灯睡觉。【心情状态：睡觉中】
```

也支持以下简写：

```text
09:00 - 10:00 逛街 ｜ 悠哉哉
10:00 - 11:00 工作 状态: 搬砖中
12:00 - 13:00 吃饭【摸鱼中】
```

## 工作流程

默认流程：

1. `astrbot_plugin_life_scheduler` 每天生成日程。
2. 本插件在配置时间读取当天日程，默认 `06:45`。
3. 解析每个日程时段的开始时间。
4. 从日程文本中提取心情状态。
5. 为当天创建定时任务。
6. 到点调用 `set_online_status` 切换 QQ 心情状态。

## 配置项

| 配置项 | 说明 | 默认值 |
| --- | --- | --- |
| `enabled` | 是否启用插件 | `true` |
| `plan_time` | 每天读取日程并安排任务的时间 | `06:45` |
| `life_scheduler_data_file` | 日程插件数据文件路径 | `/root/AstrBot-master/data/plugin_data/astrbot_plugin_life_scheduler/schedule_data.json` |
| `life_scheduler_business_time` | 日程插件每日生成时间，用于判断业务日期 | `06:30` |
| `default_status` | 未识别到状态时使用的默认状态 | `在线` |
| `set_current_immediately_after_plan` | 规划完成后是否立刻同步当前时段状态 | `true` |
| `restore_status_at_day_end` | 最后一个日程结束后是否恢复在线 | `false` |
| `status_rules` | 心情状态关键词兜底匹配规则 | 见配置文件 |

## 命令

管理员命令：

```text
/心情状态刷新
```

立即重新读取今日日程并安排任务。

```text
/心情状态规划
```

查看今天已经安排的心情状态计划。

```text
/心情状态测试 状态名
```

手动切换到某个状态，例如：

```text
/心情状态测试 悠哉哉
```

## 支持的状态识别

插件会优先读取日程中明确写出的心情状态，例如：

- 悠哉哉
- 搬砖中
- 学习中
- 摸鱼中
- 睡觉中
- 熬夜中
- 出去浪
- 想静静
- 听歌中
- 追剧中
- 元气满满

如果日程没有明确写心情状态，插件会根据 `status_rules` 做关键词兜底匹配。

## 注意事项

- 本插件不需要单独配置 NapCat HTTP 地址。
- 插件会直接复用 AstrBot 已连接的平台客户端。
- 请确保当前 AstrBot 使用的是支持 `set_online_status` 的 OneBot/NapCat 平台。
- 建议将本插件的 `plan_time` 设置得晚于日程插件生成时间。

## License

MIT
