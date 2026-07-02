# astrbot_plugin_king_glory

王者荣耀 AstrBot 插件。插件会定时抓取 [天元之弈数据站](https://tianyuanzhiyi.com/) 的公开数据，保存每日快照，并在绑定的群聊里发送高胜率/高梯队英雄、胜率、Ban 率、强度梯队、出装趋势以及较前一日的变化。

AI 分析部分使用 Agnes OpenAI-compatible API，默认模型为 `agnes-2.0-flash`。

## 功能

- 每天按 `Asia/Shanghai` 时间自动抓取数据，默认 10:00 推送日报。
- 保存每日数据快照，支持与前一日快照比较。
- 日报展示高胜率、高梯队英雄，包含胜率、出场率、Ban 率、梯队和梯度分。
- 根据胜率、出场率、Ban 率和梯队推荐今日宜上分英雄。
- 根据巅峰千强英雄出装数据归纳装备出装趋势。
- 支持英雄战力估算：表现分、巅峰分、挑战赛胜场、挑战赛开启巅峰分。
- 可使用 Agnes 生成简短的风险提醒、推荐理由和趋势推测。

## 命令

| 命令 | 说明 |
| --- | --- |
| `/king` | 查看当前日报。 |
| `/king bind` | 绑定当前群聊/会话，启用每日自动推送。 |
| `/king unbind` | 解绑当前群聊/会话。 |
| `/king refresh` | 强制刷新天元之弈数据并生成日报。 |
| `/king recommend` | 推荐今日宜上分英雄。 |
| `/king power 表现分 巅峰分 挑战赛胜场 [开启巅峰分]` | 估算英雄战力。 |
| `/king help` | 查看命令帮助。 |

示例：

```text
/king
/king bind
/king recommend
/king power 6100 2100 6 2100
```

## 安装

将插件放入 AstrBot 的插件目录：

```bash
cd AstrBot/data/plugins
git clone https://github.com/hnykxd/astrbot_Honor-of-Kings-.git astrbot_plugin_king_glory
```

然后在 AstrBot WebUI 中重载插件，或重启 AstrBot。

插件依赖：

```bash
pip install -r requirements.txt
```

通常 AstrBot 会根据插件目录中的 `requirements.txt` 自动安装依赖。

## 配置

在 AstrBot 插件配置页填写以下项目，或直接编辑：

```text
data/config/astrbot_plugin_king_glory_config.json
```

常用配置：

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `target_origins` | `[]` | 主动推送目标会话列表，推荐用 `/king bind` 自动写入。 |
| `daily_hour` | `10` | 每日推送小时，按 `Asia/Shanghai` 计算。 |
| `daily_minute` | `0` | 每日推送分钟。 |
| `site_base_url` | `https://tianyuanzhiyi.com` | 天元之弈数据站地址。 |
| `game_modes` | `[1, 3, 4, 5]` | 抓取的英雄数据模式。 |
| `main_game_mode` | `5` | 日报主模式，`5` 表示巅峰千强。 |
| `min_pick_rate` | `2.0` | 日报最低出场率阈值，避免低样本误导。 |
| `high_win_rate` | `52.0` | 高胜率阈值。 |
| `report_top_n` | `8` | 日报展示英雄数量。 |
| `equipment_fetch_limit` | `0` | 抓取出装的英雄数量；`0` 表示主模式全部英雄。 |
| `agnes_api_key` | `""` | Agnes API Key，也可用环境变量 `AGNES_API_KEY`。 |
| `agnes_base_url` | `https://apihub.agnes-ai.com/v1` | Agnes API 地址。 |
| `agnes_model` | `agnes-2.0-flash` | Agnes 模型名。 |
| `agnes_enabled` | `true` | 是否启用 AI 分析文本。 |
| `request_timeout` | `60` | 外部请求超时秒数。 |
| `max_concurrency` | `4` | 抓取出装等多请求数据时的最大并发。 |

> 仓库中的 `_conf_schema.json` 只提供空默认值,需要你自己添加自己的api key

## 数据来源与存储

数据来源为天元之弈公开接口。插件会将快照保存到：

```text
data/plugin_data/astrbot_plugin_king_glory/snapshots/
```

最近一次快照保存为：

```text
data/plugin_data/astrbot_plugin_king_glory/latest.json
```

## 注意事项

- 数据仅供参考，请以游戏内实际情况为准。
- 顶端局样本波动较大，低出场英雄可能存在误差。
- 自动推送需要先在目标群聊发送 `/king bind`。然后插件即绑定此群聊每日早上10：00自动推送
- 若 Agnes 未配置或调用失败，插件会自动降级为纯数据日报，不影响基础功能。
