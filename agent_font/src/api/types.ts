export interface ChatRequest {
  message: string
  thread_id?: string
}

export interface ChatResponse {
  reply: string
  thread_id: string
}

export interface SessionResponse {
  thread_id: string
}

export interface SessionItem {
  id: string
  title: string
  created_at: string
  updated_at: string
}

export interface HistoryMessage {
  id: string
  role: MessageRole
  content: string
  created_at: string
}

export interface UploadResponse {
  filename: string
  path: string
  size: number
}

export interface FileItem {
  name: string
  path: string
  size: number
}

export interface HealthResponse {
  status: string
  model: string
  workspace: string
}

export type StreamEvent =
  | { type: 'start'; thread_id: string }
  | { type: 'files'; filenames: string[] }
  | { type: 'tool'; status: string }
  | { type: 'token'; content: string } // 增量 token 片段
  | { type: 'done'; thread_id: string }
  | { type: 'cancelled'; thread_id: string }
  | { type: 'error'; detail: string }

export interface ChatWithFilesRequest {
  message: string
  thread_id?: string
  files: File[]
}

export type MessageRole = 'user' | 'assistant'

export interface ChatMessage {
  id: string
  role: MessageRole
  content: string
  isStreaming?: boolean
  isToolRunning?: boolean
}
