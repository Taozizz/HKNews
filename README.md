# HKNews Agent | HKNews 智能日报生成器

[English](#english) | [中文](#中文)

## English

HKNews Agent is an automated Hacker News digest generator that fetches top stories, extracts content, applies intelligent tech content filtering, generates AI-powered summaries, and produces comprehensive Markdown reports.

### 🚀 Key Features

- **Sequential Story Processing**: Efficiently fetches stories one by one until target count is reached
- **AI-Powered Tech Content Filtering**: Uses DeepSeek to identify technology-relevant stories
- **Intelligent Summarization**: Generates insights and summaries using DeepSeek AI
- **Flexible Output Formats**: Traditional and AI-generated report formats
- **Configurable Pipeline**: Extensible architecture with pluggable components
- **Comprehensive Testing**: Full test coverage with pytest framework

### 📊 Workflow Architecture

```mermaid
flowchart TD
    A[🚀 Start Workflow] --> B[📋 Load Configuration]
    B --> C[📡 Fetch Top Story IDs]
    C --> D{🔄 Process Stories<br/>Sequentially}

    D --> E[📰 Fetch Story Details]
    E --> F{🏅 Score Check}
    F -->|Score < Min| D
    F -->|Score ≥ Min| G[📄 Extract Content<br/>Optional]

    G --> H{🤖 Tech Filter Enabled?}
    H -->|No| K[📝 Generate Summary<br/>Optional]
    H -->|Yes| I[🔍 AI Tech Analysis]
    I -->|Not Tech| J[❌ Filter Out] --> D
    I -->|Is Tech| K

    K --> L[✅ Collect Story]
    L --> M{🎯 Reached Target?}
    M -->|No| D
    M -->|Yes| N[📊 Generate Report]

    N --> O{📋 Report Type}
    O -->|AI Enabled| P[🤖 AI Report Generation]
    O -->|Traditional| Q[📑 Traditional Format]

    P --> R[📁 Save to reports/]
    Q --> R
    R --> S[🎉 Complete]

    style A fill:#e1f5fe
    style S fill:#e8f5e8
    style I fill:#fff3e0
    style P fill:#f3e5f5
```

### 🏗️ Project Structure

```
HKNews/
├── agent/                 # Core orchestration
│   ├── cli.py            # Command-line interface
│   ├── config.py         # Configuration management
│   ├── workflow.py       # Main workflow orchestration
│   └── models.py         # Data models
├── tools/                # Reusable components
│   ├── fetch_hacker_news.py    # HN API client
│   ├── fetch_content.py         # Web content extraction
│   ├── content_filter.py        # AI tech content filter
│   ├── summary.py              # AI summarization
│   └── report_generator.py     # AI report generation
├── configs/              # Configuration templates
│   └── settings.example.yaml   # Configuration template
├── reports/             # Generated reports
├── scripts/             # Utility scripts
├── tests/              # Test suite
└── docs/               # Documentation
```

### ⚡ Quick Start

1. **Setup Environment**
   ```bash
   # Clone the repository
   git clone <repository-url>
   cd HKNews

   # Create virtual environment
   python3 -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate

   # Install dependencies
   pip install -r requirements.txt
   ```

2. **Configure Environment**
   ```bash
   # Copy configuration template
   cp configs/settings.example.yaml configs/settings.local.yaml

   # Set up environment variables
   export DEEPSEEK_API_KEY="your-deepseek-api-key"
   export DEEPSEEK_BASE_URL="https://api.deepseek.com"
   ```

3. **Run the Agent**
   ```bash
   # Test with dry run
   python -m agent.cli run --dry-run

   # Generate actual report
   python -m agent.cli run

   # Or use Makefile
   make run
   ```

### 🔧 Configuration

The agent uses YAML configuration with environment variable substitution:

```yaml
agent:
  max_items: 5              # Target number of stories
  min_score: 150           # Minimum HN score threshold
  enable_comments: true    # Include comment links

network:
  request_timeout: 120     # Request timeout in seconds
  max_retries: 5          # Retry attempts for failed requests
  user_agent: "HKNews-Agent/0.1"

output:
  reports_dir: "reports"   # Output directory
  include_raw_html: false  # Include raw HTML content

summary:
  enabled: true           # Enable AI summarization
  model: "deepseek-v3.1"  # DeepSeek model to use
  max_tokens: 6000        # Maximum tokens for summary
  temperature: 0.3        # Generation temperature
  insight_count: 3        # Number of insights to generate

content_filter:
  enabled: true           # Enable tech content filtering
  model: "deepseek-v3.1"  # DeepSeek model for filtering
  temperature: 0.1        # Low temperature for consistent filtering
  min_confidence_threshold: 0.7  # Minimum confidence for tech content

report:
  ai_generated: true      # Use AI for report generation
  model: "deepseek-v3.1"  # DeepSeek model for reports
  max_tokens: 2000        # Maximum tokens for report
  temperature: 0.3        # Generation temperature

credentials:
  deepseek_api_key: "${DEEPSEEK_API_KEY}"
  deepseek_base_url: "${DEEPSEEK_BASE_URL}"
```

### 🧪 Testing

```bash
# Run all tests
pytest --maxfail=1 -q

# Run with coverage
pytest --cov=agent --cov=tools

# Or use Makefile
make test
```

### 📝 CLI Commands

```bash
# Basic usage
python -m agent.cli run

# Common options
python -m agent.cli run --dry-run          # Validate configuration only
python -m agent.cli run --verbose          # Debug logging
python -m agent.cli run --output ./custom  # Custom output directory
python -m agent.cli run --config ./custom.yaml  # Custom config file
```

### 🤖 AI Features

- **Tech Content Filtering**: Automatically identifies technology-relevant stories using AI
- **Intelligent Summarization**: Generates concise summaries and key insights
- **AI Report Generation**: Creates comprehensive reports with analysis and trends
- **Configurable Models**: Support for different DeepSeek models and parameters

---

## 中文

HKNews Agent 是一个智能化的 Hacker News 日报生成器，能够自动抓取热门故事、提取内容、智能筛选科技相关内容、生成AI摘要，并输出综合性的 Markdown 报告。

### 🚀 核心特性

- **顺序故事处理**：高效地逐个获取故事，直到达到目标数量
- **AI 科技内容过滤**：使用 DeepSeek 智能识别科技相关故事
- **智能摘要生成**：使用 DeepSeek AI 生成洞察和摘要
- **灵活输出格式**：支持传统和 AI 生成的报告格式
- **可配置管道**：可扩展架构，支持插件化组件
- **全面测试覆盖**：使用 pytest 框架的完整测试覆盖

### 📊 工作流程架构

```mermaid
flowchart TD
    A[🚀 启动工作流] --> B[📋 加载配置]
    B --> C[📡 获取热门故事ID列表]
    C --> D{🔄 顺序处理故事}

    D --> E[📰 获取故事详情]
    E --> F{🏅 分数检查}
    F -->|分数 < 最低分| D
    F -->|分数 ≥ 最低分| G[📄 提取内容<br/>可选]

    G --> H{🤖 启用科技过滤?}
    H -->|否| K[📝 生成摘要<br/>可选]
    H -->|是| I[🔍 AI 科技内容分析]
    I -->|非科技| J[❌ 过滤掉] --> D
    I -->|是科技| K

    K --> L[✅ 收集故事]
    L --> M{🎯 达到目标数量?}
    M -->|否| D
    M -->|是| N[📊 生成报告]

    N --> O{📋 报告类型}
    O -->|AI 启用| P[🤖 AI 报告生成]
    O -->|传统| Q[📑 传统格式]

    P --> R[📁 保存到 reports/]
    Q --> R
    R --> S[🎉 完成]

    style A fill:#e1f5fe
    style S fill:#e8f5e8
    style I fill:#fff3e0
    style P fill:#f3e5f5
```

### 🏗️ 项目结构

```
HKNews/
├── agent/                 # 核心编排模块
│   ├── cli.py            # 命令行界面
│   ├── config.py         # 配置管理
│   ├── workflow.py       # 主要工作流编排
│   └── models.py         # 数据模型
├── tools/                # 可复用组件
│   ├── fetch_hacker_news.py    # HN API 客户端
│   ├── fetch_content.py         # 网页内容提取
│   ├── content_filter.py        # AI 科技内容过滤器
│   ├── summary.py              # AI 摘要生成
│   └── report_generator.py     # AI 报告生成
├── configs/              # 配置模板
│   └── settings.example.yaml   # 配置模板
├── reports/             # 生成的报告
├── scripts/             # 实用脚本
├── tests/              # 测试套件
└── docs/               # 文档
```

### ⚡ 快速开始

1. **环境设置**
   ```bash
   # 克隆仓库
   git clone <repository-url>
   cd HKNews

   # 创建虚拟环境
   python3 -m venv .venv
   source .venv/bin/activate  # Windows: .venv\Scripts\activate

   # 安装依赖
   pip install -r requirements.txt
   ```

2. **配置环境**
   ```bash
   # 复制配置模板
   cp configs/settings.example.yaml configs/settings.local.yaml

   # 设置环境变量
   export DEEPSEEK_API_KEY="你的-deepseek-api-key"
   export DEEPSEEK_BASE_URL="https://api.deepseek.com"
   ```

3. **运行代理**
   ```bash
   # 测试运行（不生成报告）
   python -m agent.cli run --dry-run

   # 生成实际报告
   python -m agent.cli run

   # 或使用 Makefile
   make run
   ```

### 🔧 配置说明

代理使用 YAML 配置，支持环境变量替换：

```yaml
agent:
  max_items: 5              # 目标故事数量
  min_score: 150           # 最低 HN 分数阈值
  enable_comments: true    # 包含评论链接

network:
  request_timeout: 120     # 请求超时时间（秒）
  max_retries: 5          # 失败请求重试次数
  user_agent: "HKNews-Agent/0.1"

output:
  reports_dir: "reports"   # 输出目录
  include_raw_html: false  # 包含原始 HTML 内容

summary:
  enabled: true           # 启用 AI 摘要
  model: "deepseek-v3.1"  # 使用的 DeepSeek 模型
  max_tokens: 6000        # 摘要最大 token 数
  temperature: 0.3        # 生成温度
  insight_count: 3        # 生成洞察数量

content_filter:
  enabled: true           # 启用科技内容过滤
  model: "deepseek-v3.1"  # 过滤使用的 DeepSeek 模型
  temperature: 0.1        # 低温度保证一致性过滤
  min_confidence_threshold: 0.7  # 科技内容最低置信度

report:
  ai_generated: true      # 使用 AI 生成报告
  model: "deepseek-v3.1"  # 报告生成使用的 DeepSeek 模型
  max_tokens: 2000        # 报告最大 token 数
  temperature: 0.3        # 生成温度

credentials:
  deepseek_api_key: "${DEEPSEEK_API_KEY}"
  deepseek_base_url: "${DEEPSEEK_BASE_URL}"
```

### 🧪 运行测试

```bash
# 运行所有测试
pytest --maxfail=1 -q

# 运行覆盖率测试
pytest --cov=agent --cov=tools

# 或使用 Makefile
make test
```

### 📝 CLI 命令

```bash
# 基本用法
python -m agent.cli run

# 常用选项
python -m agent.cli run --dry-run          # 仅验证配置
python -m agent.cli run --verbose          # 调试日志
python -m agent.cli run --output ./custom  # 自定义输出目录
python -m agent.cli run --config ./custom.yaml  # 自定义配置文件
```

### 🤖 AI 功能特性

- **科技内容过滤**：使用 AI 自动识别科技相关故事
- **智能摘要生成**：生成简洁的摘要和关键洞察
- **AI 报告生成**：创建包含分析和趋势的综合报告
- **可配置模型**：支持不同的 DeepSeek 模型和参数

### 📊 性能优化

- **顺序获取**：按需逐个获取故事详情，避免不必要的 API 调用
- **智能过滤**：提前过滤低分故事，节省处理时间
- **缓存机制**：优化重复请求的性能
- **错误处理**：健壮的错误处理和重试机制

### 🔧 开发指南

```bash
# 代码检查
make lint

# 格式化代码
make format

# 运行完整测试套件
make test

# 清理生成文件
make clean
```

### 📁 输出示例

生成的报告保存在 `reports/` 目录，命名格式为 `YYYY-MM-DD-HHMM-hn-digest.md`，包含：

- **概览信息**：处理的故事数量、过滤统计
- **故事详情**：标题、链接、分数、作者、评论数
- **AI 摘要**：每个故事的智能摘要（如果启用）
- **关键洞察**：AI 生成的关键点和趋势分析（如果启用）
- **完整报告**：AI 生成的综合分析报告（如果启用）

### 🤝 贡献指南

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/amazing-feature`)
3. 提交更改 (`git commit -m 'Add some amazing feature'`)
4. 推送到分支 (`git push origin feature/amazing-feature`)
5. 开启 Pull Request

### 📄 许可证

本项目采用 MIT 许可证 - 查看 [LICENSE](LICENSE) 文件了解详情。