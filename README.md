# HKNews Agent

HKNews Agent 是一个自动化 Hacker News 日报生产器：定期抓取热门帖子，提取正文与关键信息，通过 DeepSeek 摘要服务整理洞察，并将结果输出为 Markdown 报告。仓库已经具备完整的命令行入口、可扩展的工具模块、配置模板与测试骨架，方便在此基础上迭代。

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
  B --> C[tools.fetch_hacker_news<br/>抓取热门故事 ID]
  C --> D[tools.filter_posts<br/>筛选去重]
  D --> E[tools.fetch_content<br/>拉取正文与元数据]
  E --> F[tools.summarize_content<br/>调用 DeepSeek 摘要]
  F --> G[agent.report_builder<br/>汇总洞察]
  G --> H[reports/YYYY-MM-DD-hn-digest.md<br/>输出 Markdown]
  G --> I[日志 / stdout<br/>状态回传]
```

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
