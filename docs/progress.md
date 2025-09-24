# 开发进展报告

## 已完成
- 完成 CLI、配置加载与目录基线，`python -m agent.cli run` 支持 dry run/真实输出目录参数。
- 引入 `DecisionContext` 与 `PromptBundle`，dry run 会生成包含上下文、计划工具、系统/用户提示的预览 JSON。
- 强化 `FetchHackerNews`：返回热门条目排名、提交时间、讨论链接与 age 指标，支持 Agent 做优先级判断。
- 强化 `FetchContent`：实施正文去噪、摘要压缩、作者/发布时间/站点元数据抽取，并计算近似字数。
- 新增 `FetchComments` 与讨论模型，采集热度指标和代表性评论并输出到报告与摘要。
- 完成外链扩展策略：解析正文外链并受限抓取，生成参考摘要以辅助深度阅读。
- 新增 `MarkdownReportWriter`，输出带 Front Matter 的 Markdown，记录工具调用顺序、媒体使用情况并附带结构/可读性校验结果。
- 写入 `decision-log.jsonl`，记录每次运行的故事选择及评论热度，支撑后续回放。
- 更新端到端测试：覆盖 dry run 计划、Front Matter 校验、内容元数据展示；所有测试通过。

## 下一步规划
- 完善调度与运行状态缓存，为每日定时运行奠定基础。
- 补充工具层单元测试与异常分支覆盖，提升回归信心。
- 评估外链抓取策略，完成 M2 剩余的 “外链拓展” 项并引入相关测试。
