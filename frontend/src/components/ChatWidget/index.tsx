import { useEffect, useRef, useState } from 'react'
import { Bot, Minimize2, Maximize2, RefreshCw, X } from 'lucide-react'
import { useChatStore } from '../../store/useStore'
import { useWebSocket } from '../../hooks/useWebSocket'
import { MessageBubble } from './MessageBubble'
import { InputBar } from './InputBar'
import { TypingIndicator } from './TypingIndicator'
import { Message } from '../../types'
import { cn } from '../../utils/cn'

function generateSessionId() {
  const stored = localStorage.getItem('chat_session_id')
  if (stored) return stored
  const id = crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).slice(2)
  localStorage.setItem('chat_session_id', id)
  return id
}

interface Props {
  businessName?: string
  primaryColor?: string
  position?: 'bottom-right' | 'bottom-left'
  embedded?: boolean  // true = always visible, no floating button
}

export function ChatWidget({
  businessName = 'Support',
  embedded = false,
}: Props) {
  const sessionId = generateSessionId()
  const { messages, isTyping, isHandoff, addMessage, clearMessages } = useChatStore()
  const { sendMessage } = useWebSocket(sessionId)
  const [isOpen, setIsOpen] = useState(embedded)
  const [isMinimized, setIsMinimized] = useState(false)
  const bottomRef = useRef<HTMLDivElement>(null)

  // Scroll to bottom on new messages
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isTyping])

  // Add welcome message on mount
  useEffect(() => {
    if (messages.length === 0) {
      addMessage({
        id: 'welcome',
        role: 'assistant',
        content: `Hi! 👋 I'm the ${businessName} support assistant. How can I help you today?`,
        created_at: new Date().toISOString(),
        suggestions: ['Track my order', 'Return an item', 'Talk to a human'],
      })
    }
  }, [])

  const handleSend = (text: string) => {
    const userMsg: Message = {
      id: crypto.randomUUID?.() || Math.random().toString(36).slice(2),
      role: 'user',
      content: text,
      created_at: new Date().toISOString(),
    }
    addMessage(userMsg)
    sendMessage(text)
  }

  const handleSuggestion = (text: string) => handleSend(text)

  const handleReset = () => {
    localStorage.removeItem('chat_session_id')
    clearMessages()
    window.location.reload()
  }

  if (!isOpen && !embedded) {
    return (
      <button
        onClick={() => setIsOpen(true)}
        className="fixed bottom-6 right-6 w-14 h-14 bg-brand-600 text-white rounded-full
                   shadow-lg hover:bg-brand-700 transition-all hover:scale-105
                   flex items-center justify-center z-50"
      >
        <Bot className="w-7 h-7" />
      </button>
    )
  }

  return (
    <div
      className={cn(
        'flex flex-col bg-white shadow-2xl border border-gray-200 overflow-hidden',
        embedded
          ? 'w-full h-full rounded-2xl'
          : 'fixed bottom-6 right-6 w-96 rounded-2xl z-50',
        !embedded && isMinimized ? 'h-14' : !embedded ? 'h-[600px]' : '',
      )}
    >
      {/* Header */}
      <div className="flex items-center gap-3 px-4 py-3 bg-brand-600 text-white flex-shrink-0">
        <div className="relative">
          <div className="w-9 h-9 rounded-full bg-white/20 flex items-center justify-center">
            <Bot className="w-5 h-5" />
          </div>
          <span className="absolute -bottom-0.5 -right-0.5 w-3 h-3 bg-green-400 rounded-full border-2 border-brand-600" />
        </div>
        <div className="flex-1">
          <p className="font-semibold text-sm">{businessName}</p>
          <p className="text-xs text-brand-200">
            {isHandoff ? 'Connecting to agent…' : 'AI Support • Online'}
          </p>
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={handleReset}
            title="New conversation"
            className="p-1.5 hover:bg-white/10 rounded-lg transition-colors"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
          {!embedded && (
            <>
              <button
                onClick={() => setIsMinimized(!isMinimized)}
                className="p-1.5 hover:bg-white/10 rounded-lg transition-colors"
              >
                {isMinimized ? <Maximize2 className="w-4 h-4" /> : <Minimize2 className="w-4 h-4" />}
              </button>
              <button
                onClick={() => setIsOpen(false)}
                className="p-1.5 hover:bg-white/10 rounded-lg transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </>
          )}
        </div>
      </div>

      {/* Messages */}
      {!isMinimized && (
        <>
          <div className="flex-1 overflow-y-auto p-4 space-y-4 bg-gray-50">
            {messages.map((msg) => (
              <MessageBubble
                key={msg.id}
                message={msg}
                onSuggestionClick={handleSuggestion}
              />
            ))}
            {isTyping && (
              <div className="flex gap-2">
                <div className="w-8 h-8 rounded-full bg-gray-200 flex items-center justify-center flex-shrink-0">
                  <Bot className="w-4 h-4 text-gray-600" />
                </div>
                <TypingIndicator />
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          {/* Input */}
          <InputBar
            onSend={handleSend}
            disabled={false}
            placeholder={isHandoff ? 'Waiting for agent…' : 'Type a message…'}
          />
        </>
      )}
    </div>
  )
}
