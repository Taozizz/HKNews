# HKNews Agent

HKNews Agent 是一个面向 Hacker News 抓取与洞察生成的自动化工作流。仓库目前提供可运行的 CLI 骨架与基础测试，支持快速验证目录结构、配置加载与报告输出。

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
