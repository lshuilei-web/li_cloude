# Agent 工作区

## 目录说明

| 目录 | 用途 |
|------|------|
| `uploads/` | 放置用户上传的 PDF、Word、PPT、Excel 等原始文件 |
| `cache/` | MarkItDown 转换后的 Markdown 缓存（自动生成） |

## 使用方式

1. 将文件放入 `uploads/`（例如 `uploads/report.pdf`）
2. 启动 Agent 后提问：`请分析 uploads/report.pdf`
3. Agent 会调用 `convert_document` 转为 Markdown 后回答

## 支持转换的格式

PDF、Word、PowerPoint、Excel、HTML、CSV、JSON、XML、EPUB、ZIP 等。
