# HKNews Agent

HKNews Agent 的核心目标是每天生成一份 Hacker News 热门日报。Agent 会自主挑选值得追踪的热门帖子，抓取原文与讨论内容，调用总结与洞察工具，并决定输出 Markdown 报告的最终结构与呈现方式。仓库已经具备完整的命令行入口、可扩展的工具模块、配置模板与测试骨架，方便在此基础上迭代。

## 项目概览
- `agent/` 负责整体编排，包括 CLI、配置解析、任务调度与报告渲染。
- `tools/` 存放 Hacker News 抓取、正文解析、摘要生成等可独立复用的工具组件。
- `reports/` 按 `reports/YYYY-MM-DD-hn-digest.md` 生成日报，可提交至版本控制做结果对比。
- `configs/` 提供模板配置（例如 `settings.example.yaml`），本地机密放入 `.env` 或 `configs/settings.local.yaml`。
- `scripts/` 暴露批处理入口（如 CI 启动命令），`tests/` 使用 `pytest` 覆盖关键行为，`docs/` 保留设计文档与开发说明。

## Agent 工作流
```mermaid
flowchart TD
  A[触发运行<br/>CLI / 调度器] --> B[加载配置<br/>configs/settings.*.yaml]
  B --> C[构建决策上下文<br/>agent.workflow]
  C --> D{Dry Run?}
  D -->|是| E[写入预览计划 JSON<br/>reports/*-dry-run-preview.json]
  D -->|否| F[tools.fetch_hacker_news<br/>抓取热点并返回排名]
  F --> G[采样评论热度与亮点<br/>tools.fetch_comments]
  G --> H[按需抓取正文与元数据<br/>tools.fetch_content]
  H --> I[调用 DeepSeek 摘要<br/>tools.summary]
  I --> J[组合 Markdown + Front Matter<br/>agent.reporting.MarkdownReportWriter]
  J --> K[reports/YYYY-MM-DD-hn-digest.md<br/>输出 Markdown]
  J --> L[decision-log.jsonl<br/>记录决策记忆]
  J --> M[日志 / stdout<br/>记录工具使用信息]
```

## Agent 决策范围
- 动态决定抓取深度：是否追加正文外链、媒体资源或上下游项目背景。
- 判断是否需要拉取评论与用户讨论，并挑选有代表性的观点纳入日报。
- 选择是否引用图片、代码片段或表格，保持 Markdown 的可读性与信息密度。
- 自主设计日报章节布局（如概览、重点洞察、讨论热度、延伸阅读），并在 `reports/` 下输出最终结构。

## 报告约束与校验
- 每次运行会生成带 Front Matter 的 Markdown，记录 `tools_used`、`story_ids`、`media_budget`、`validation` 等元数据，便于回放与比对。
- `configs/settings.*` 中的 `output.max_media_items` 控制每篇文章最多展示的媒体素材数量；`output.enforce_structure` 切换结构校验。
- 当 Markdown 结构或长度不符合约束时，工作流会回退至精简模板并在日志与 Front Matter 中标记 `rolled_back: true`。
- 运行结束会追记 `decision-log.jsonl`，记录每篇上榜故事的得分与评论热度，支撑后续复盘与跳过策略。
- `output.external.max_links` 控制自动抓取的参考外链数量，若开启 `include_raw_html` 会解析正文中的外部链接并生成简要摘要。

## 环境准备
1. 创建并激活虚拟环境：
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
2. 安装依赖：
   ```bash
   pip install -r requirements.txt
   ```

也可以直接运行 `make install`，脚本会自动创建 `.venv` 并安装依赖。

## 运行 CLI
CLI 入口位于 `agent/cli.py`，提供 `run` 子命令：
```bash
python -m agent.cli run
```
该命令会读取 `configs/settings.local.yaml`（不存在时回退至 `configs/settings.example.yaml`），生成带时间戳的 Markdown 报告至 `reports/` 目录。常用参数：
- `--dry-run`：仅验证配置与输出路径，不生成报告。
- `--output <path>`：自定义报告目录。
- `--config <path>`：指定配置文件路径。
- `--verbose`：输出调试级日志。

也可以使用 Makefile：
```bash
make run
```

### 查看决策日志
生成日报后，可以快速浏览决策记录：
```bash
python -m agent.cli decisions --limit 5
```
该命令默认读取 `reports/decision-log.jsonl` 并按时间倒序展示得分、评论热度与参考链接数量。

## DeepSeek 摘要配置
摘要与洞察依赖 DeepSeek 的 OpenAI 兼容接口，默认读取配置中的 `summary` 与 `credentials` 段落：

```json
{
  "summary": {
    "enabled": true,
    "model": "deepseek-chat",
    "max_tokens": 600,
    "temperature": 0.3
  },
  "credentials": {
    "deepseek_api_key": "sk-...",
    "deepseek_base_url": "https://api.deepseek.com"
  }
}
```

- 安装依赖：`pip install openai`（已写入 `requirements.txt`）。
- `deepseek_base_url` 可以使用 `https://api.deepseek.com` 或 `https://api.deepseek.com/v1`，内部会自动补齐 `/v1` 后缀。
- 如果需要兼容不同环境，可将上述键设置为环境变量占位符（例如 `${DEEPSEEK_API_KEY}`），并在运行前导出变量。

当配置缺失或凭据无效时，工作流会跳过摘要生成并在日志中给出提示。

## 运行测试
项目使用 `pytest`：
```bash
pytest --maxfail=1 -q
```
或借助 Makefile：
```bash
make test
```
当前测试覆盖 CLI Dry Run 与报告输出行为。后续可在 `tests/` 中补充工具层及端到端用例。
