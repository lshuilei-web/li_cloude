import { ChatPage } from '@/components/chat/ChatPage'
import { Toaster } from '@/components/ui/sonner'

function App() {
  return (
    <>
      <ChatPage />
      <Toaster richColors position="top-center" />
    </>
  )
}

export default App
