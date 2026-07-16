# StudySpace — AI 智能助手

一个前后端分离的 AI 对话应用，基于 LangGraph ReAct Agent 构建。支持多轮对话、文件上传分析、联网搜索、GPT 式多会话管理，对话历史持久化到 Neon PostgreSQL，并通过 Redis 缓存降低数据库读压力。

## 项目结构

```
studyspace/
├── langgraph_test/          # 后端：LangGraph Agent + FastAPI
│   ├── agent/               # Agent 图、工具、文档转换
│   ├── api/                 # REST / SSE API
│   ├── cache/               # Redis 缓存层
│   ├── db/                  # PostgreSQL 会话/消息持久化
│   └── workspace/           # 文件上传与转换缓存目录
└── doubao/stu_agent/        # 前端：React 聊天 UI
    └── src/
        ├── api/             # 后端 API 封装
        ├── components/chat/ # 聊天页、侧栏、消息气泡
        └── hooks/           # useChat 等状态逻辑
```

## 技术栈

### 后端（`langgraph_test`）

| 类别 | 技术 |
|------|------|
| 语言 | Python 3.13+ |
| 包管理 | uv |
| Agent 框架 | LangGraph、LangChain |
| LLM | OpenAI 兼容 API（如 Qwen-Plus） |
| Web 框架 | FastAPI + Uvicorn |
| 数据库 | Neon PostgreSQL（SQLAlchemy ORM） |
| Agent 状态 | LangGraph PostgresSaver（checkpoint） |
| 缓存 | Redis Cloud（redis-py，cache-aside） |
| 工具 | Firecrawl（搜索/抓取）、MarkItDown（文档转 Markdown）、文件读写 |

### 前端（`doubao/stu_agent`）

| 类别 | 技术 |
|------|------|
| 框架 | React 19 + TypeScript |
| 构建 | Vite 8 |
| 样式 | Tailwind CSS 4 |
| 组件 | shadcn/ui、Base UI |
| HTTP | axios（REST）、fetch（SSE 流式） |
| Markdown | react-markdown + remark-gfm |

## 功能

### 对话能力

- **流式回复**：Token 级 SSE 流式输出，打字机效果
- **多轮上下文**：LangGraph checkpoint 按 `thread_id` 持久化 Agent 状态
- **工具调用**：联网搜索、网页抓取、获取当前时间、文档转换、工作区文件读写

### 文件与附件

- 支持 PDF、Word、PPT、Excel、TXT、Markdown 等格式
- 前端选文件后暂存于浏览器，发送时一并上传
- 后端将附件转为 Markdown 注入对话

### 会话管理（GPT 风格）

- 左侧会话侧栏：新建对话、切换会话、删除会话
- 会话标题自动取自首条用户消息
- 刷新页面后从数据库恢复历史消息

### 数据与缓存

- **PostgreSQL**：`sessions` / `messages` 表存储 UI 展示用对话历史
- **Redis**：缓存会话列表与历史消息读路径，写操作后自动失效
- **本地文件**：`workspace/uploads/` 存上传文件，`workspace/cache/` 存文档转换缓存

## 环境准备

### 必需服务

1. **Neon PostgreSQL** — 提供 `DATABASE_URL`
2. **Redis Cloud** — 提供 `REDIS_HOST` / `REDIS_PORT` / `REDIS_PASSWORD`（或 `REDIS_URL`）
3. **LLM API** — 如阿里云 DashScope（Qwen）
4. **Firecrawl API** — 联网搜索与网页抓取

### 后端环境变量

在 `langgraph_test/.env` 中配置（示例，请替换为真实值）：

```env
# LLM
MODEL_NAME="qwen-plus"
OPEN_API_KEY="your-api-key"
OPENAI_BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"

# 工具
FIRECRAWL_API_KEY="your-firecrawl-key"

# 数据库
DATABASE_URL="postgresql://user:pass@host/neondb?sslmode=require"

# Redis（二选一：显式配置 或 REDIS_URL）
REDIS_HOST="your-redis-host.db.redis.io"
REDIS_PORT="18591"
REDIS_USERNAME="default"
REDIS_PASSWORD="your-redis-password"
```

### 前端代理

开发环境下，Vite 将 `/api` 代理到 `http://127.0.0.1:8000`，无需额外配置。

## 如何启动

### 1. 启动后端

```bash
cd langgraph_test

# 安装依赖（首次）
uv sync

# 启动 API 服务
uv run uvicorn api.app:app --reload --host 127.0.0.1 --port 8000
```

验证：访问 http://127.0.0.1:8000/health ，应返回 `status: ok` 且 `redis: ok`。

### 2. 启动前端

```bash
cd doubao/stu_agent

# 安装依赖（首次）
npm install

# 启动开发服务器
npm run dev
```

访问 http://localhost:5173 即可使用。

### 3. 生产构建（可选）

```bash
# 前端
cd doubao/stu_agent
npm run build
npm run preview

# 后端（去掉 --reload）
cd langgraph_test
uv run uvicorn api.app:app --host 0.0.0.0 --port 8000
```

## 主要 API

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/health` | 健康检查（含 Redis 状态） |
| GET | `/sessions` | 获取会话列表 |
| POST | `/sessions` | 创建新会话 |
| GET | `/sessions/{id}/messages` | 获取会话历史消息 |
| DELETE | `/sessions/{id}` | 删除会话 |
| POST | `/chat/stream` | 流式对话（JSON） |
| POST | `/chat/stream-with-files` | 流式对话（含附件，multipart） |
| POST | `/upload` | 单独上传文件到工作区 |
| GET | `/files` | 列出已上传文件 |

## 架构概览

```
浏览器 (React)
    │  REST + SSE
    ▼
FastAPI
    ├── ChatRepository ──► Neon PostgreSQL (sessions / messages)
    ├── RedisCache     ──► Redis Cloud (读缓存)
    └── LangGraph Agent ──► PostgresSaver (checkpoint)
            └── Tools: Firecrawl / MarkItDown / 文件读写
```

## 注意事项

- `.env` 含敏感凭据，**不要提交到 Git**
- Redis 为必填依赖，连接失败时后端无法启动
- 切换数据库后，旧的本地 `checkpoints.db`（SQLite）数据不会自动迁移
- 文档转换依赖 MarkItDown，部分格式可能需要系统安装额外组件（如 ffmpeg）
