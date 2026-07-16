import { useCallback, useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'

import {
  chatStream,
  chatStreamWithFiles,
  cancelSession,
  createSession,
  deleteSession,
  getSessionMessages,
  listSessions,
} from '@/api/agent'
import { ApiError } from '@/api/client'
import type { ChatMessage, SessionItem, StreamEvent } from '@/api/types'
import { createStreamContentBatcher } from '@/hooks/useRafStreamContent'

const ACTIVE_SESSION_KEY = 'active_session_id'

function createMessageId(): string {
  return crypto.randomUUID()
}

function toChatMessages(items: Awaited<ReturnType<typeof getSessionMessages>>): ChatMessage[] {
  return items.map((item) => ({
    id: item.id,
    role: item.role,
    content: item.content,
  }))
}

export function useChat() {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [sessions, setSessions] = useState<SessionItem[]>([])
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null)
  const [isLoading, setIsLoading] = useState(false)
  const [isInitializing, setIsInitializing] = useState(true)
  const abortRef = useRef<AbortController | null>(null)
  const streamBatcherRef = useRef<ReturnType<typeof createStreamContentBatcher> | null>(null)

  const refreshSessions = useCallback(async () => {
    const items = await listSessions()
    setSessions(items)
    return items
  }, [])

  const loadSessionMessages = useCallback(async (sessionId: string) => {
    const history = await getSessionMessages(sessionId)
    setMessages(toChatMessages(history))
    setActiveSessionId(sessionId)
    localStorage.setItem(ACTIVE_SESSION_KEY, sessionId)
  }, [])

  useEffect(() => {
    let cancelled = false

    async function init() {
      try {
        let items = await listSessions()
        if (cancelled) return

        const storedId = localStorage.getItem(ACTIVE_SESSION_KEY)
        const storedExists = storedId && items.some((item) => item.id === storedId)

        if (storedExists && storedId) {
          const history = await getSessionMessages(storedId)
          if (cancelled) return
          setSessions(items)
          setActiveSessionId(storedId)
          setMessages(toChatMessages(history))
          return
        }

        if (items.length > 0) {
          const latest = items[0]
          const history = await getSessionMessages(latest.id)
          if (cancelled) return
          setSessions(items)
          setActiveSessionId(latest.id)
          setMessages(toChatMessages(history))
          localStorage.setItem(ACTIVE_SESSION_KEY, latest.id)
          return
        }

        const session = await createSession()
        if (cancelled) return
        items = await listSessions()
        setSessions(items)
        setActiveSessionId(session.thread_id)
        setMessages([])
        localStorage.setItem(ACTIVE_SESSION_KEY, session.thread_id)
      } catch (error) {
        const message = error instanceof ApiError ? error.message : '初始化失败'
        toast.error(message)
      } finally {
        if (!cancelled) {
          setIsInitializing(false)
        }
      }
    }

    void init()
    return () => {
      cancelled = true
    }
  }, [])

  const stop = useCallback(() => {
    if (activeSessionId) {
      void cancelSession(activeSessionId).catch(() => undefined)
    }
    streamBatcherRef.current?.flushNow()
    streamBatcherRef.current?.cancel()
    streamBatcherRef.current = null
    abortRef.current?.abort()
    abortRef.current = null
    setIsLoading(false)
    setMessages((prev) =>
      prev.map((msg) =>
        msg.isStreaming || msg.isToolRunning
          ? { ...msg, isStreaming: false, isToolRunning: false }
          : msg,
        ),
    )
  }, [activeSessionId])

  const sendMessage = useCallback(
    async (content: string, files: File[] = []) => {
      const trimmed = content.trim()
      if ((!trimmed && files.length === 0) || isLoading || !activeSessionId) {
        return
      }

      const attachmentLabel =
        files.length > 0 ? `\n\n📎 ${files.map((file) => file.name).join(', ')}` : ''
      const userDisplayContent = (trimmed || '请分析附件') + attachmentLabel

      const userMessage: ChatMessage = {
        id: createMessageId(),
        role: 'user',
        content: userDisplayContent,
      }
      const assistantId = createMessageId()
      const assistantMessage: ChatMessage = {
        id: assistantId,
        role: 'assistant',
        content: '',
        isStreaming: true,
      }

      setMessages((prev) => [...prev, userMessage, assistantMessage])
      setIsLoading(true)

      const controller = new AbortController()
      abortRef.current = controller

      const batcher = createStreamContentBatcher(assistantId, setMessages)
      streamBatcherRef.current = batcher

      const handleStreamEvent = (event: StreamEvent) => {
        if (event.type === 'start') {
          setActiveSessionId(event.thread_id)
          localStorage.setItem(ACTIVE_SESSION_KEY, event.thread_id)
          return
        }

        if (event.type === 'files') {
          batcher.flushNow()
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantId ? { ...msg, isToolRunning: true } : msg,
            ),
          )
          return
        }

        if (event.type === 'tool') {
          batcher.flushNow()
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantId ? { ...msg, isToolRunning: true } : msg,
            ),
          )
          return
        }

        if (event.type === 'token') {
          batcher.appendToken(event.content)
          return
        }

        if (event.type === 'done') {
          batcher.flushNow()
          setActiveSessionId(event.thread_id)
          localStorage.setItem(ACTIVE_SESSION_KEY, event.thread_id)
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantId
                ? { ...msg, isStreaming: false, isToolRunning: false }
                : msg,
            ),
          )
          void refreshSessions()
          return
        }

        if (event.type === 'cancelled') {
          batcher.flushNow()
          setActiveSessionId(event.thread_id)
          localStorage.setItem(ACTIVE_SESSION_KEY, event.thread_id)
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantId
                ? { ...msg, isStreaming: false, isToolRunning: false }
                : msg,
            ),
          )
          void refreshSessions()
          return
        }

        if (event.type === 'error') {
          batcher.flushNow()
          toast.error(event.detail)
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantId
                ? {
                    ...msg,
                    content: msg.content || `错误：${event.detail}`,
                    isStreaming: false,
                    isToolRunning: false,
                  }
                : msg,
            ),
          )
        }
      }

      try {
        if (files.length > 0) {
          await chatStreamWithFiles(
            { message: trimmed, thread_id: activeSessionId, files },
            handleStreamEvent,
            controller.signal,
          )
        } else {
          await chatStream(
            { message: trimmed, thread_id: activeSessionId },
            handleStreamEvent,
            controller.signal,
          )
        }
      } catch (error) {
        batcher.flushNow()
        if (controller.signal.aborted) {
          return
        }
        const message = error instanceof Error ? error.message : '发送失败'
        toast.error(message)
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === assistantId
              ? {
                  ...msg,
                  content: msg.content || `错误：${message}`,
                  isStreaming: false,
                  isToolRunning: false,
                }
              : msg,
          ),
        )
      } finally {
        batcher.flushNow()
        batcher.cancel()
        if (streamBatcherRef.current === batcher) {
          streamBatcherRef.current = null
        }
        if (abortRef.current === controller) {
          abortRef.current = null
        }
        setIsLoading(false)
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === assistantId && msg.isStreaming
              ? { ...msg, isStreaming: false, isToolRunning: false }
              : msg,
          ),
        )
      }
    },
    [activeSessionId, isLoading, refreshSessions],
  )

  const newSession = useCallback(async () => {
    if (isLoading) return
    stop()
    try {
      const session = await createSession()
      const items = await refreshSessions()
      setActiveSessionId(session.thread_id)
      setMessages([])
      localStorage.setItem(ACTIVE_SESSION_KEY, session.thread_id)
      if (items.length === 0) {
        setSessions([{ id: session.thread_id, title: '新对话', created_at: new Date().toISOString(), updated_at: new Date().toISOString() }])
      }
    } catch (error) {
      const message = error instanceof ApiError ? error.message : '创建会话失败'
      toast.error(message)
    }
  }, [isLoading, refreshSessions, stop])

  const selectSession = useCallback(
    async (sessionId: string) => {
      if (isLoading || sessionId === activeSessionId) return
      stop()
      try {
        await loadSessionMessages(sessionId)
      } catch (error) {
        const message = error instanceof ApiError ? error.message : '加载会话失败'
        toast.error(message)
      }
    },
    [activeSessionId, isLoading, loadSessionMessages, stop],
  )

  const removeSession = useCallback(
    async (sessionId: string) => {
      if (isLoading) return
      try {
        await deleteSession(sessionId)
        const items = await refreshSessions()

        if (sessionId === activeSessionId) {
          if (items.length > 0) {
            await loadSessionMessages(items[0].id)
          } else {
            const session = await createSession()
            setActiveSessionId(session.thread_id)
            setMessages([])
            localStorage.setItem(ACTIVE_SESSION_KEY, session.thread_id)
            await refreshSessions()
          }
        }
      } catch (error) {
        const message = error instanceof ApiError ? error.message : '删除会话失败'
        toast.error(message)
      }
    },
    [activeSessionId, isLoading, loadSessionMessages, refreshSessions],
  )

  return {
    messages,
    sessions,
    activeSessionId,
    isLoading,
    isInitializing,
    sendMessage,
    stop,
    newSession,
    selectSession,
    removeSession,
  }
}
