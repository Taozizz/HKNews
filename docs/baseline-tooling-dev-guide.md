# HKNews 项目基线与工具封装开发指南

## 文档目的
- 明确初始项目基线（目录、依赖、配置、质量保障）的落地步骤。
- 规范工具封装方式，确保 Deepseek Agent 能稳定调用，并便于后续扩展。
- 作为开发团队 onboarding 文档，指引首个可运行版本的交付。

## 背景摘要
HKNews 智能体需要定期从 Hacker News 抓取热门条目，并融合原文、外链与评论生成洞察型 Markdown 报告。实现路径依赖稳定的工程基线与高质量的工具封装，两者是整个自主工作流的“地基”。

---

## 项目基线建设

### 1. 代码仓库与目录结构
- 建议采用如下分层，支持 Agent、工具、配置、产物解耦：
  ```text
  HKNews/
  ├─ agent/                # 主体逻辑、提示词、工作流管理
  ├─ tools/                # Hacker News & 内容抓取相关工具实现
  ├─ reports/              # 自动生成的 Markdown 成果
  ├─ configs/              # 运行参数、API Key 模板、抓取阈值
  ├─ scripts/              # 一键运行、测试、运维脚本
  ├─ tests/                # 单元 & 集成测试
  ├─ docs/                 # 文档（含本文件）
  ├─ pyproject.toml / requirements.txt
  └─ README.md
  ```
- 在首个提交中即放置占位文件（`.gitkeep`）及 README，确保目录结构清晰。

### 2. 运行时与依赖管理
- 语言：推荐 Python 3.11+。
- 依赖管理：
  - 轻量起步使用 `requirements.txt`；若团队熟悉 Poetry，可直接使用 `pyproject.toml`。
  - 关键依赖初版建议：
    - `httpx` 或 `requests`：HTTP 请求。
    - `beautifulsoup4` / `selectolax`：正文提取。
    - `tenacity`：重试机制。
    - `pydantic`：数据模型与校验。
    - `markdownify`（可选）：将 HTML 转 Markdown。
- 约定基础脚本：
  - `make install` / `scripts/setup.sh`：创建虚拟环境、安装依赖。
  - `make lint`、`make test`、`make run`：后续集成 CI/CD。

### 3. 配置与密钥管理
- 在 `configs/` 下创建：
  - `settings.example.yaml`：包含 Hacker News API、抓取并发度、请求重试次数、代理设置等。
  - 本地私密配置使用 `.env` 或 `settings.local.yaml`，并在 `.gitignore` 中排除。
- 在 Agent 启动前加载配置，统一由 `ConfigManager`（可放置于 `agent/config.py`）提供。

### 4. 质量与可观测性基线
- 日志：使用标准库 `logging` 配置 INFO/DEBUG 级别；输出包含工具名、目标 URL、耗时、失败原因。
- 异常处理：
  - 统一定义 `HKNewsError` 基类，细分 `FetchError`、`ParseError`、`ToolInvocationError`。
  - 在工具层捕获第三方异常并转换为内部异常。
- 测试：
  - 最小单元测试覆盖工具的 happy path 与错误分支。
  - 预留集成测试骨架（例如：在 CI 中使用录制的 HTTP fixture）。
- 观测：
  - `reports/` 中生成的文件命名 `YYYY-MM-DD-hn-digest.md`。
  - `logs/`（可选）用于持久化运行日志，便于复盘。

### 5. 交付清单（项目基线完成标准）
- 完成目录 scaffold 与 README。
- 虚拟环境/依赖安装脚本可执行。
- 至少一个工具的示例调用在 REPL 或 CLI 下可运行。
- 有基础日志与错误转换逻辑。
- `make test` 或等价命令返回成功（即便测试用例暂为占位）。

---

## 工具封装规范

### 1. 设计原则
- **单一职责**：每个工具聚焦一个外部操作（抓取、摘要、洞察）。
- **显式输入/输出**：使用 Pydantic 模型或 dataclass 描述参数与返回值。
- **幂等与可重试**：支持超时、幂等重试，并记录重试次数。
- **失败可解释**：异常需写明 URL、HTTP 状态、解析失败根因。
- **可扩展**：后续可挂载更多工具时，保持统一接口（如 `run(request: ToolRequest) -> ToolResponse`）。

### 2. 通用接口约定
- 目录放置在 `tools/`，每个工具独立文件夹：
  ```text
  tools/
  ├─ base.py            # 抽象基类、通用异常、数据模型
  ├─ fetch_hn/
  │  ├─ __init__.py
  │  ├─ client.py       # 调用 Hacker News API
  │  └─ schemas.py
  ├─ fetch_content/
  │  ├─ crawler.py
  │  └─ parser.py
  ├─ summary/
  │  └─ summarizer.py
  └─ insights/
     └─ generator.py
  ```
- 工具基类示例：
  ```python
  from abc import ABC, abstractmethod
  from pydantic import BaseModel

  class ToolRequest(BaseModel):
      request_id: str

  class ToolResponse(BaseModel):
      request_id: str
      success: bool
      payload: dict | None = None
      error: str | None = None

  class BaseTool(ABC):
      name: str

      @abstractmethod
      def run(self, request: ToolRequest) -> ToolResponse:
          ...
  ```
- Deepseek Agent 通过工具注册表（例如 `agent/tools_registry.py`）统一管理，便于 run-time introspection。

### 3. 核心工具规范

#### 3.1 `FetchHackerNews`
- **功能**：获取 Top N 热门条目元数据。
- **输入**：
  - `limit` (int, default 10)
  - `min_score` (可选)：过滤低热度条目。
- **输出**：`HNItem` 列表（含 id、title、url、score、by、time、descendants）。
- **实现要点**：
  - 使用官方 Firebase API（`https://hacker-news.firebaseio.com/v0`）；可配置 base URL。
  - 支持缓存 Top Stories ID，减少重复请求。
  - 对失败 ID 实施退避重试。
- **测试建议**：Mock API 响应，覆盖空列表、部分失败场景。

#### 3.2 `FetchContent`
- **功能**：抓取指定 URL 正文，可选递归外链。
- **输入**：
  - `url` (str)
  - `enable_recursive` (bool, default False)
  - `max_depth`、`timeout` 等可配置。
- **输出**：
  - `ArticleContent` 数据模型：`url`、`title`、`content_markdown`、`raw_html`、`links`。
- **实现要点**：
  - 使用 `httpx` 异步客户端；允许自定义 header/user-agent。
  - HTML 解析优先选择 `readability-lxml` 或 `selectolax`。
  - 对非 200 响应抛出 `FetchError`，并写入详细日志。
- **扩展**：可选实现对 PDF/JSON 的适配器。

#### 3.3 评论抓取策略
- HN 评论可通过 `item/{id}.json` 获取。
- 若评论需求重，则可拆分 `FetchComments` 工具，复用 `HNItem` 中的子项 ID。
- 处理深层评论时，控制最大深度与数量，避免指数级抓取。

#### 3.4 `Summary`
- **功能**：对抓取内容及评论进行结构化摘要。
- **输入**：
  - `ArticleContent`
  - 可选评论列表、提炼目标（如 TL;DR、要点、反对观点）。
- **输出**：
  - `SummaryBundle`：包含 `highlights`、`key_quotes`、`risks`、`references`。
- **实现要点**：
  - 首版可调用大模型 API（如 Deepseek R1）；需在配置层设置 prompt 模板与温度。
  - 对超长输入做分段处理，再合并。
- **测试建议**：使用小样本 prompt + 录制响应进行回放测试。

#### 3.5 `GenerateInsights`
- **功能**：融合多个摘要与评论，产出可执行洞察。
- **输入**：多个 `SummaryBundle`、上下文（行业标签、趋势偏好）。
- **输出**：`InsightBundle`：`title`、`analysis`、`implication`、`confidence`。
- **实现要点**：
  - 模型提示词强调：输出结构化 Markdown，列举趋势、机会、风险。
  - 支持可选的“对比历史”开关，允许接入缓存数据。
- **测试建议**：
  - 构造固定输入，验证输出字段完整性。
  - 检查异常路径（模型调用失败时的降级策略）。

### 4. 工具流水线联动
- 在 `agent/workflow.py` 中编排：
  1. 调用 `FetchHackerNews` 获取候选条目。
  2. 根据策略筛选（评分、关键词、历史记录）。
  3. 对入选条目调用 `FetchContent` & 评论抓取。
  4. 将内容输入 `Summary` → `GenerateInsights`。
  5. 汇总至 `ReportBuilder`，写入 `reports/`。
- 建议通过事件总线或简化的状态机记录每步结果，支撑断点续跑。

### 5. 工具封装完成标准
- 每个工具均有：
  - 规范的请求/响应模型。
  - 日志与错误转换。
  - 至少一个单元测试。
  - README 或 docstring，说明使用方式与限制。
- 工具注册表可被 Agent 成功加载，`make run tools.smoke`（示例命令）通过。

---

## 迭代建议
1. **先行交付**：优先完成 `FetchHackerNews` + `FetchContent` + 简易报告输出，跑通端到端链路。
2. **质量加固**：加上缓存、重试、日志、测试，稳定日常运行。
3. **智能增强**：强化摘要与洞察的提示词、引入评论情感分析、主题聚类等。
4. **自动化运维**：加入定时任务、CI/CD、告警通知，提升可持续运行能力。

## 参考
- [Hacker News Firebase API](https://github.com/HackerNews/API)
- [Readability-LXML](https://github.com/buriy/python-readability)
- [Pydantic Documentation](https://docs.pydantic.dev/)

