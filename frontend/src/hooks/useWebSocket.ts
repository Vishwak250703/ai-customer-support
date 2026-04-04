import { useEffect, useRef, useCallback } from 'react'
import { useChatStore } from '../store/useStore'
import { Message } from '../types'
import { v4 as uuidv4 } from 'uuid'

// Simple uuid polyfill (avoid extra dep)
function randomId() {
  return Math.random().toString(36).slice(2) + Date.now().toString(36)
}

export function useWebSocket(sessionId: string | null) {
  const ws = useRef<WebSocket | null>(null)
  const { addMessage, setTyping, setHandoff, setSessionId } = useChatStore()

  const connect = useCallback(() => {
    if (!sessionId || ws.current?.readyState === WebSocket.OPEN) return

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const url = `${protocol}//${window.location.host}/api/v1/chat/ws/${sessionId}`
    const socket = new WebSocket(url)
    ws.current = socket

    socket.onopen = () => {
      setSessionId(sessionId)
    }

    socket.onmessage = (evt) => {
      try {
        const event = JSON.parse(evt.data)
        setTyping(false)

        if (event.type === 'typing') {
          setTyping(event.data?.typing ?? false)
          return
        }

        if (event.type === 'connected') return

        if (event.type === 'message' || event.type === 'handoff') {
          const data = event.data
          if (event.type === 'handoff') setHandoff(true)

          const msg: Message = {
            id: randomId(),
            role: 'assistant',
            content: data.message,
            intent: data.intent,
            confidence: data.confidence,
            requires_handoff: data.requires_handoff,
            sentiment: data.sentiment,
            suggestions: data.suggestions || [],
            sources: data.sources || [],
            created_at: new Date().toISOString(),
          }
          addMessage(msg)
        }

        if (event.type === 'error') {
          addMessage({
            id: randomId(),
            role: 'assistant',
            content: event.data?.message || 'An error occurred.',
            created_at: new Date().toISOString(),
          })
        }
      } catch {
        // ignore parse errors
      }
    }

    socket.onerror = () => {
      setTyping(false)
    }

    socket.onclose = () => {
      ws.current = null
      // Reconnect after 3 seconds
      setTimeout(() => connect(), 3000)
    }
  }, [sessionId, addMessage, setTyping, setHandoff, setSessionId])

  const sendMessage = useCallback(
    (text: string, extra?: Record<string, string>) => {
      if (ws.current?.readyState === WebSocket.OPEN) {
        ws.current.send(JSON.stringify({ message: text, ...extra }))
        setTyping(true)
      }
    },
    [setTyping],
  )

  const disconnect = useCallback(() => {
    ws.current?.close()
    ws.current = null
  }, [])

  useEffect(() => {
    connect()
    return () => disconnect()
  }, [connect, disconnect])

  return { sendMessage, isConnected: ws.current?.readyState === WebSocket.OPEN }
}
