import { AlertTriangle, Bot, User, CheckCircle } from 'lucide-react'
import { Message } from '../../types'
import { cn } from '../../utils/cn'
import { format } from 'date-fns'

interface Props {
  message: Message
  onSuggestionClick?: (text: string) => void
}

const sentimentColors: Record<string, string> = {
  positive: 'text-green-600',
  negative: 'text-red-500',
  neutral: 'text-gray-400',
}

export function MessageBubble({ message, onSuggestionClick }: Props) {
  const isUser = message.role === 'user'
  const time = format(new Date(message.created_at), 'HH:mm')

  return (
    <div className={cn('flex gap-2 animate-slide-up', isUser ? 'flex-row-reverse' : 'flex-row')}>
      {/* Avatar */}
      <div
        className={cn(
          'flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center',
          isUser ? 'bg-brand-600' : 'bg-gray-200',
        )}
      >
        {isUser ? (
          <User className="w-4 h-4 text-white" />
        ) : (
          <Bot className="w-4 h-4 text-gray-600" />
        )}
      </div>

      <div className={cn('flex flex-col gap-1 max-w-[80%]', isUser ? 'items-end' : 'items-start')}>
        {/* Bubble */}
        <div
          className={cn(
            'px-4 py-2.5 rounded-2xl text-sm leading-relaxed',
            isUser
              ? 'bg-brand-600 text-white rounded-br-sm'
              : message.requires_handoff
              ? 'bg-amber-50 border border-amber-200 text-amber-900 rounded-bl-sm'
              : 'bg-gray-100 text-gray-800 rounded-bl-sm',
          )}
        >
          {message.requires_handoff && (
            <div className="flex items-center gap-1.5 mb-1.5 text-amber-700 font-medium text-xs">
              <AlertTriangle className="w-3.5 h-3.5" />
              Connecting to human agent…
            </div>
          )}
          <p className="whitespace-pre-wrap">{message.content}</p>

          {/* Sources */}
          {!isUser && message.sources && message.sources.length > 0 && (
            <div className="mt-2 pt-2 border-t border-gray-200">
              <p className="text-xs text-gray-500">
                Sources: {message.sources.join(', ')}
              </p>
            </div>
          )}
        </div>

        {/* Meta */}
        <div className="flex items-center gap-2 text-xs text-gray-400">
          <span>{time}</span>
          {!isUser && message.confidence !== undefined && (
            <span
              className={cn(
                'flex items-center gap-1',
                message.confidence > 0.8 ? 'text-green-500' : 'text-amber-500',
              )}
            >
              <CheckCircle className="w-3 h-3" />
              {Math.round(message.confidence * 100)}%
            </span>
          )}
          {!isUser && message.sentiment && (
            <span className={cn(sentimentColors[message.sentiment] || 'text-gray-400')}>
              {message.sentiment}
            </span>
          )}
        </div>

        {/* Quick suggestions */}
        {!isUser && message.suggestions && message.suggestions.length > 0 && (
          <div className="flex flex-wrap gap-1.5 mt-1">
            {message.suggestions.map((s, i) => (
              <button
                key={i}
                onClick={() => onSuggestionClick?.(s)}
                className="text-xs px-3 py-1.5 bg-white border border-brand-200 text-brand-700
                           rounded-full hover:bg-brand-50 transition-colors"
              >
                {s}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
