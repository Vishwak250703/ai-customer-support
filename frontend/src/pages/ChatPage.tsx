import { ChatWidget } from '../components/ChatWidget'

export function ChatPage() {
  return (
    <div className="min-h-screen bg-gradient-to-br from-brand-50 to-gray-100 flex items-center justify-center p-4">
      <div className="w-full max-w-lg h-[700px]">
        <ChatWidget
          businessName="AI Support"
          embedded={true}
        />
      </div>
    </div>
  )
}
