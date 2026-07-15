import { useEffect, useState } from 'react'
import { Bot } from 'lucide-react'
import { toast } from 'sonner'

import { health } from '@/api/agent'
import { ApiError } from '@/api/client'
import { ChatInput } from '@/components/chat/ChatInput'
import { MessageList } from '@/components/chat/MessageList'
import { SessionSidebar } from '@/components/chat/SessionSidebar'
import { Badge } from '@/components/ui/badge'
import { CardDescription, CardTitle } from '@/components/ui/card'
import { useChat } from '@/hooks/useChat'

export function ChatPage() {
  const {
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
  } = useChat()
  const [modelName, setModelName] = useState<string>('')
  const [isOnline, setIsOnline] = useState(false)

  useEffect(() => {
    void health()
      .then((data) => {
        setModelName(data.model)
        setIsOnline(data.status === 'ok')
      })
      .catch((error) => {
        setIsOnline(false)
        const message = error instanceof ApiError ? error.message : '无法连接后端服务'
        toast.error(message)
      })
  }, [])

  return (
    <div className="flex h-dvh bg-background">
      <SessionSidebar
        sessions={sessions}
        activeSessionId={activeSessionId}
        isLoading={isLoading || isInitializing}
        onNewSession={() => void newSession()}
        onSelectSession={(id) => void selectSession(id)}
        onDeleteSession={(id) => void removeSession(id)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="border-b px-4 py-3">
          <div className="mx-auto flex max-w-3xl items-center gap-3">
            <div className="flex size-9 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <Bot className="size-5" />
            </div>
            <div>
              <CardTitle className="text-base">AI 助手</CardTitle>
              <CardDescription className="flex items-center gap-2">
                <Badge variant={isOnline ? 'secondary' : 'destructive'}>
                  {isOnline ? '在线' : '离线'}
                </Badge>
                {modelName && <span>{modelName}</span>}
              </CardDescription>
            </div>
          </div>
        </header>

        <MessageList messages={messages} isInitializing={isInitializing} />

        <ChatInput
          onSend={(message, files) => void sendMessage(message, files)}
          isLoading={isLoading}
          onStop={stop}
          disabled={isInitializing}
        />
      </div>
    </div>
  )
}
