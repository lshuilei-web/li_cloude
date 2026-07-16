import { apiClient } from '@/api/client'
import type {
  ChatRequest,
  ChatWithFilesRequest,
  FileItem,
  HealthResponse,
  HistoryMessage,
  SessionItem,
  SessionResponse,
  StreamEvent,
  UploadResponse,
} from '@/api/types'

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api'

export async function health(): Promise<HealthResponse> {
  const { data } = await apiClient.get<HealthResponse>('/health')
  return data
}

export async function createSession(): Promise<SessionResponse> {
  const { data } = await apiClient.post<SessionResponse>('/sessions')
  return data
}

export async function listSessions(): Promise<SessionItem[]> {
  const { data } = await apiClient.get<SessionItem[]>('/sessions')
  return data
}

export async function getSessionMessages(threadId: string): Promise<HistoryMessage[]> {
  const { data } = await apiClient.get<HistoryMessage[]>(`/sessions/${threadId}/messages`)
  return data
}

export async function deleteSession(threadId: string): Promise<void> {
  await apiClient.delete(`/sessions/${threadId}`)
}

export async function cancelSession(threadId: string): Promise<void> {
  await apiClient.post(`/sessions/${threadId}/cancel`)
}

export async function listFiles(): Promise<FileItem[]> {
  const { data } = await apiClient.get<FileItem[]>('/files')
  return data
}

export async function uploadFile(file: File): Promise<UploadResponse> {
  const formData = new FormData()
  formData.append('file', file)
  const { data } = await apiClient.post<UploadResponse>('/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

function parseSseChunk(chunk: string): StreamEvent | null {
  const line = chunk.trim()
  if (!line.startsWith('data:')) {
    return null
  }
  try {
    return JSON.parse(line.slice(5).trim()) as StreamEvent
  } catch {
    return null
  }
}

async function readSseStream(
  response: Response,
  onEvent: (event: StreamEvent) => void,
): Promise<void> {
  const reader = response.body?.getReader()
  if (!reader) {
    onEvent({ type: 'error', detail: '无法读取响应流' })
    return
  }

  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) {
      break
    }

    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop() ?? ''

    for (const part of parts) {
      const event = parseSseChunk(part)
      if (event) {
        onEvent(event)
      }
    }
  }

  if (buffer.trim()) {
    const event = parseSseChunk(buffer)
    if (event) {
      onEvent(event)
    }
  }
}

async function handleStreamResponse(
  response: Response,
  onEvent: (event: StreamEvent) => void,
): Promise<void> {
  if (!response.ok) {
    let detail = '流式请求失败'
    try {
      const body = (await response.json()) as { detail?: string }
      if (body.detail) {
        detail = body.detail
      }
    } catch {
      // ignore parse errors
    }
    onEvent({ type: 'error', detail })
    return
  }

  await readSseStream(response, onEvent)
}

export async function chatStream(
  req: ChatRequest,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${API_BASE}/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
    signal,
  })

  await handleStreamResponse(response, onEvent)
}

export async function chatStreamWithFiles(
  req: ChatWithFilesRequest,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const formData = new FormData()
  formData.append('message', req.message)
  if (req.thread_id) {
    formData.append('thread_id', req.thread_id)
  }
  for (const file of req.files) {
    formData.append('files', file)
  }

  const response = await fetch(`${API_BASE}/chat/stream-with-files`, {
    method: 'POST',
    body: formData,
    signal,
  })

  await handleStreamResponse(response, onEvent)
}
