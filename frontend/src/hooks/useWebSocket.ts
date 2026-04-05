import { useEffect, useRef, useCallback } from 'react'
import { useChatStore } from '../store/useStore'
import { Message } from '../types'

function randomId() {
  return Math.random().toString(36).slice(2) + Date.now().toString(36)
}

export function useWebSocket(sessionId: string | null) {
  const ws = useRef<WebSocket | null>(null)
  const streamingIdRef = useRef<string | null>(null)   // tracks in-flight stream ID

  const {
    addMessage,
    setTyping,
    setHandoff,
    setSessionId,
    startStreaming,
    appendToken,
    finalizeStream,
  } = useChatStore()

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
      let event: { type: string; data?: any }
      try {
        event = JSON.parse(evt.data)
      } catch {
        return
      }

      const { type, data } = event

      // ── Non-streaming events (early exits, errors) ─────────────────────────

      if (type === 'connected') return

      if (type === 'typing') {
        setTyping(data?.typing ?? false)
        return
      }

      if (type === 'error') {
        setTyping(false)
        addMessage({
          id: randomId(),
          role: 'assistant',
          content: data?.message || 'An error occurred. Please try again.',
          created_at: new Date().toISOString(),
        })
        return
      }

      // Regular (non-streaming) message or handoff (spam / human request / escalation)
      if (type === 'message' || type === 'handoff') {
        setTyping(false)
        if (type === 'handoff') setHandoff(true)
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
        return
      }

      // ── Streaming events ───────────────────────────────────────────────────

      if (type === 'stream_start') {
        setTyping(false)
        const id = randomId()
        streamingIdRef.current = id
        startStreaming(id)
        return
      }

      if (type === 'stream_token') {
        appendToken(data?.token ?? '')
        return
      }

      if (type === 'stream_end') {
        // Finalise the streaming message with metadata from the server
        finalizeStream({
          intent: data?.intent,
          confidence: data?.confidence,
          requires_handoff: data?.requires_handoff,
          sentiment: data?.sentiment,
          suggestions: data?.suggestions || [],
          sources: data?.sources || [],
        })
        streamingIdRef.current = null
        return
      }
    }

    socket.onerror = () => {
      setTyping(false)
    }

    socket.onclose = () => {
      ws.current = null
      // Auto-reconnect after 3 s
      setTimeout(() => connect(), 3000)
    }
  }, [sessionId, addMessage, setTyping, setHandoff, setSessionId, startStreaming, appendToken, finalizeStream])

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
