# HKNews 项目架构与工作流分析

## 项目概述

HKNews Agent 是一个自主的 AI 驱动系统，用于生成每日 Hacker News 摘要报告。通过 DeepSeek 模型的决策能力，自动选择、获取、总结和编排热门 HN 文章生成结构化的 Markdown 报告。

## 总体架构

```mermaid
graph TB
    subgraph "CLI Layer"
        CLI[CLI Interface<br/>cli.py]
    end

    subgraph "Configuration Layer"
        CONFIG[Configuration Management<br/>config.py]
        YAML[settings.yaml]
    end

    subgraph "Core Agent Layer"
        WF[Workflow Engine<br/>workflow.py]
        AC[Agent Controller<br/>controller.py]
        MODELS[Data Models<br/>models.py]
        DECISIONS[Decision Logger<br/>decisions.py]
    end

    subgraph "Tools Layer"
        FHN[Fetch HackerNews<br/>fetch_hacker_news.py]
        FC[Fetch Content<br/>fetch_content.py]
        FCOM[Fetch Comments<br/>fetch_comments.py]
        SUM[DeepSeek Summarizer<br/>summary.py]
    end

    subgraph "Output Layer"
        RP[Report Writer<br/>reporting.py]
        PROMPTS[Prompt Engineering<br/>prompts.py]
    end

    subgraph "External Services"
        HN[Hacker News API]
        LLM[DeepSeek LLM]
        WEB[Web Content]
    end

    CLI --> CONFIG
    CLI --> WF
    CONFIG --> WF
    CONFIG --> AC
    WF --> AC
    WF --> RP
    WF --> MODELS
    WF --> DECISIONS
    AC --> LLM
    AC --> PROMPTS
    WF --> FHN
    WF --> FC
    WF --> FCOM
    WF --> SUM
    FHN --> HN
    FC --> WEB
    FCOM --> HN
    SUM --> LLM
    RP --> MODELS
    YAML --> CONFIG
```

## 核心模块详细架构

### 1. Agent 模块核心组件

```mermaid
classDiagram
    class AppSettings {
        +AgentConfig agent
        +NetworkConfig network
        +OutputConfig output
        +CommentsConfig comments
        +SummaryConfig summary
        +PlannerConfig planner
        +CredentialsConfig credentials
        +load_settings() AppSettings
    }

    class Workflow {
        -AppSettings settings
        -AgentController controller
        -MarkdownReportWriter reporter
        +run() str
        +_build_story_digests() List[StoryDigest]
        +_build_decision_context() DecisionContext
    }

    class AgentController {
        -OpenAI client
        -PlannerConfig config
        +plan(DecisionContext, List[StoryMetadata]) AgentPlan
        +_request_plan() str
        +_build_default_plan() AgentPlan
    }

    class MarkdownReportWriter {
        -OutputConfig config
        -DefaultMarkdownComposer composer
        +write(List[StoryDigest]) str
        +_validate_markdown() bool
    }

    class DecisionLogger {
        +log_decision(DecisionRecord)
        +read_decision_log() List[DecisionRecord]
        +parse_decision_line() DecisionRecord
    }

    AppSettings --> Workflow
    Workflow --> AgentController
    Workflow --> MarkdownReportWriter
    Workflow --> DecisionLogger
    AgentController --> "DeepSeek API"
```

### 2. 数据流和工作流程

```mermaid
sequenceDiagram
    participant CLI
    participant Workflow as Workflow Engine
    participant Controller as Agent Controller
    participant Tools as Tools Package
    participant LLM as DeepSeek LLM
    participant Reporter as Report Writer

    CLI->>Workflow: run()

    Note over Workflow: Phase 1: Story Discovery
    Workflow->>Tools: FetchHackerNews.run()
    Tools->>Tools: Get top stories from HN API
    Tools-->>Workflow: List[HackerNewsItem]

    Note over Workflow: Phase 2: AI Planning
    Workflow->>Controller: plan(context, candidates)
    Controller->>LLM: Generate execution plan
    Note over Controller,LLM: Analyze stories, decide tools, set priorities
    LLM-->>Controller: Tool sequence + story selection
    Controller-->>Workflow: AgentPlan

    Note over Workflow: Phase 3: Content Processing
    loop For each selected story
        Workflow->>Tools: FetchContent.run(url)
        Tools-->>Workflow: ArticleContent

        alt If comments enabled
            Workflow->>Tools: FetchComments.run(story_id)
            Tools-->>Workflow: CommentThread
        end

        alt If AI summarization enabled
            Workflow->>Tools: DeepSeekSummarizer.run()
            Tools->>LLM: Summarize content + comments
            LLM-->>Tools: SummaryResult
            Tools-->>Workflow: Enhanced digest
        end
    end

    Note over Workflow: Phase 4: Report Generation
    Workflow->>Reporter: write(story_digests)
    Reporter-->>Workflow: markdown_path

    Note over Workflow: Phase 5: Decision Logging
    Workflow->>Workflow: Log decisions and reasoning

    Workflow-->>CLI: Report path + stats
```

### 3. Tools 模块架构

```mermaid
graph LR
    subgraph "Data Acquisition"
        FHN[FetchHackerNews<br/>Stories from HN API]
        FC[FetchContent<br/>Article text extraction]
        FCOM[FetchComments<br/>Discussion analysis]
    end

    subgraph "AI Processing"
        SUM[DeepSeekSummarizer<br/>Content summarization]
    end

    subgraph "Data Models"
        HNI[HackerNewsItem]
        FC_MODEL[FetchedContent]
        CT[CommentThread]
        SR[SummaryResult]
    end

    subgraph "External APIs"
        HNAPI[Hacker News<br/>Firebase API]
        WEB[Web Content<br/>HTTP requests]
        DSAPI[DeepSeek API<br/>OpenAI compatible]
    end

    FHN --> HNI
    FC --> FC_MODEL
    FCOM --> CT
    SUM --> SR

    FHN --> HNAPI
    FC --> WEB
    FCOM --> HNAPI
    SUM --> DSAPI
```

### 4. 配置系统架构

```mermaid
graph TD
    subgraph "Configuration Sources"
        LOCAL[settings.local.yaml<br/>Secrets + overrides]
        EXAMPLE[settings.example.yaml<br/>Template + defaults]
        ENV[Environment Variables<br/>${DEEPSEEK_API_KEY}]
    end

    subgraph "Pydantic Models"
        APP[AppSettings]
        AGENT[AgentConfig<br/>max_items, min_score]
        NET[NetworkConfig<br/>timeouts, retries]
        OUT[OutputConfig<br/>budgets, structure]
        COM[CommentsConfig<br/>harvesting params]
        SUM[SummaryConfig<br/>LLM settings]
        PLAN[PlannerConfig<br/>controller settings]
        CRED[CredentialsConfig<br/>API keys]
    end

    subgraph "Runtime Components"
        WF[Workflow]
        CONTROLLER[AgentController]
        TOOLS[Tools Package]
        REPORTER[ReportWriter]
    end

    LOCAL --> APP
    EXAMPLE --> APP
    ENV --> APP

    APP --> AGENT
    APP --> NET
    APP --> OUT
    APP --> COM
    APP --> SUM
    APP --> PLAN
    APP --> CRED

    AGENT --> WF
    NET --> TOOLS
    OUT --> REPORTER
    COM --> TOOLS
    SUM --> TOOLS
    PLAN --> CONTROLLER
    CRED --> CONTROLLER
```

## 关键工作流详解

### 1. 智能决策流程

Agent Controller 使用 DeepSeek LLM 进行自主决策：

1. **上下文构建**：历史决策、当前候选文章、工具能力
2. **计划生成**：LLM 分析并生成工具执行序列
3. **计划验证**：解析和验证 LLM 输出
4. **fallback 机制**：如果 LLM 失败，使用默认策略

### 2. 内容处理管道

```mermaid
flowchart LR
    subgraph "Story Processing Pipeline"
        STORY[Story Metadata] --> CONTENT[Content Fetch]
        CONTENT --> COMMENTS[Comments Analysis]
        COMMENTS --> SUMMARY[AI Summarization]
        SUMMARY --> DIGEST[Story Digest]

        CONTENT --> |ArticleContent| CLEANING[Content Cleaning]
        COMMENTS --> |CommentThread| HIGHLIGHTS[Extract Highlights]
        SUMMARY --> |SummaryResult| INSIGHTS[Generate Insights]

        CLEANING --> DIGEST
        HIGHLIGHTS --> DIGEST
        INSIGHTS --> DIGEST
    end
```

### 3. 报告生成系统

```mermaid
graph TB
    subgraph "Report Generation"
        DIGESTS[Story Digests] --> COMPOSER[Markdown Composer]
        CONFIG[Output Config] --> COMPOSER

        COMPOSER --> FRONTMATTER[YAML Front Matter]
        COMPOSER --> STRUCTURE[Report Structure]
        COMPOSER --> CONTENT[Content Assembly]

        FRONTMATTER --> VALIDATION[Structure Validation]
        STRUCTURE --> VALIDATION
        CONTENT --> VALIDATION

        VALIDATION --> |Pass| OUTPUT[Final Markdown]
        VALIDATION --> |Fail| FALLBACK[Fallback Report]
        FALLBACK --> OUTPUT
    end
```

## 详细模块分析

### Agent 模块

**核心组件及职责**：

1. **CLI Layer** (`cli.py`)
   - 应用程序入口点和命令行接口
   - 提供 `run` (执行工作流) 和 `decisions` (检查决策日志) 命令
   - 处理配置加载、日志设置和参数解析

2. **Configuration Management** (`config.py`)
   - 集中式配置和设置管理
   - 定义所有配置方面的 Pydantic 模型
   - 支持环境变量替换和配置层级

3. **Data Models** (`models.py`)
   - 共享数据结构和类型定义
   - 核心模型包括 `StoryMetadata`、`ArticleContent`、`StoryDigest` 等
   - 提供数据层之间的清晰分离

4. **Agent Controller** (`controller.py`)
   - LLM 驱动的规划和决策引擎
   - 与 DeepSeek LLM 集成进行自主规划
   - 处理计划解析、验证和回退策略

5. **Main Workflow** (`workflow.py`)
   - 主要编排引擎，协调所有工作流阶段
   - 候选故事获取、工具执行协调、故事摘要构建
   - 外部引用扩展和报告生成

6. **Reporting System** (`reporting.py`)
   - Markdown 报告生成和验证
   - 结构验证与回退、字数预算执行
   - 媒体资源集成和前置元数据生成

### Tools 模块

**专业工具分析**：

1. **FetchHackerNews** (`fetch_hacker_news.py`)
   - 从 Firebase API 获取热门 HN 故事
   - 按最小分数阈值过滤，实现重试逻辑

2. **FetchContent** (`fetch_content.py`)
   - 下载和提取文章 URL 的清洁文本内容
   - 高级 HTML 解析和内容提取，元数据提取

3. **FetchComments** (`fetch_comments.py`)
   - 检索和处理 HN 评论讨论
   - 智能评论遍历，计算讨论"热度评分"

4. **DeepSeekSummarizer** (`summary.py`)
   - 使用 DeepSeek API 进行 AI 驱动的摘要
   - 生成文章摘要和见解，评论亮点摘要

### 配置和测试

**配置系统**：
- 层级配置加载 (local.yaml → example.yaml)
- 环境变量替换支持
- Pydantic 模型验证

**测试策略**：
- 全面的测试固件与存根实现
- 集成测试覆盖 CLI 到报告生成
- 输出验证和决策跟踪测试

## 技术特点

### 1. 自主决策能力
- 基于 LLM 的动态工具选择
- 上下文感知的内容筛选
- 智能回退机制

### 2. 模块化设计
- 清晰的关注点分离
- 可插拔的工具架构
- 强类型的数据模型

### 3. 可观测性
- 完整的决策审计日志
- JSONL 格式的结构化记录
- CLI 工具支持决策分析

### 4. 鲁棒性设计
- 全面的错误处理
- 网络请求重试机制
- 内容验证和清理

这个架构展现了一个设计良好的自主代理系统，具备清晰的模块边界、强大的错误处理能力和全面的决策透明度。通过 DeepSeek 模型的智能决策和多工具协作，能够自动化生成高质量的 Hacker News 内容摘要报告。