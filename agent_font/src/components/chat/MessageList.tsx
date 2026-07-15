import { useEffect, useRef } from 'react'

import type { ChatMessage } from '@/api/types'
import { MessageBubble } from '@/components/chat/MessageBubble'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Skeleton } from '@/components/ui/skeleton'

interface MessageListProps {
  messages: ChatMessage[]
  isInitializing?: boolean
}

export function MessageList({ messages, isInitializing }: MessageListProps) {
  const bottomRef = useRef<HTMLDivElement>(null)
  const scrollRafRef = useRef<number | null>(null)
  const wasStreamingRef = useRef(false)

  const isStreaming = messages.some((message) => message.isStreaming)

  useEffect(() => {
    if (scrollRafRef.current != null) {
      cancelAnimationFrame(scrollRafRef.current)
    }

    const endedStreaming = wasStreamingRef.current && !isStreaming
    wasStreamingRef.current = isStreaming

    scrollRafRef.current = requestAnimationFrame(() => {
      scrollRafRef.current = null
      bottomRef.current?.scrollIntoView({
        behavior: isStreaming ? 'auto' : endedStreaming ? 'smooth' : 'smooth',
      })
    })

    return () => {
      if (scrollRafRef.current != null) {
        cancelAnimationFrame(scrollRafRef.current)
        scrollRafRef.current = null
      }
    }
  }, [messages, isStreaming])

  if (isInitializing) {
    return (
      <div className="flex flex-1 flex-col gap-4 p-4">
        <Skeleton className="h-16 w-2/3" />
        <Skeleton className="ml-auto h-12 w-1/2" />
        <Skeleton className="h-20 w-3/4" />
      </div>
    )
  }

  if (messages.length === 0) {
    return (
      <div className="flex flex-1 items-center justify-center p-8 text-center">
        <div className="max-w-md space-y-2">
          <h2 className="text-lg font-medium">开始对话</h2>
          <p className="text-sm text-muted-foreground">
            你可以提问、联网搜索，或上传 PDF、Word、Excel 等文件让 AI 分析。
          </p>
        </div>
      </div>
    )
  }

  return (
    <ScrollArea className="flex-1 px-4">
      <div className="mx-auto flex max-w-3xl flex-col gap-6 py-4">
        {messages.map((message) => (
          <MessageBubble key={message.id} message={message} />
        ))}
        <div ref={bottomRef} />
      </div>
    </ScrollArea>
  )
}
