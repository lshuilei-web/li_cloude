import type { Dispatch, SetStateAction } from 'react'

import type { ChatMessage } from '@/api/types'

interface StreamContentBatcher {
  appendToken: (chunk: string) => void
  flushNow: () => void
  cancel: () => void
}

export function createStreamContentBatcher(
  assistantId: string,
  setMessages: Dispatch<SetStateAction<ChatMessage[]>>,
): StreamContentBatcher {
  let pendingContent = ''
  let rafId: number | null = null

  const flushContent = () => {
    rafId = null
    const content = pendingContent
    setMessages((prev) =>
      prev.map((msg) =>
        msg.id === assistantId ? { ...msg, content, isToolRunning: false } : msg,
      ),
    )
  }

  const scheduleFlush = () => {
    if (rafId != null) {
      return
    }
    rafId = requestAnimationFrame(flushContent)
  }

  const appendToken = (chunk: string) => {
    pendingContent += chunk
    scheduleFlush()
  }

  const flushNow = () => {
    if (rafId != null) {
      cancelAnimationFrame(rafId)
      rafId = null
    }
    flushContent()
  }

  const cancel = () => {
    if (rafId != null) {
      cancelAnimationFrame(rafId)
      rafId = null
    }
  }

  return { appendToken, flushNow, cancel }
}
