import React from 'react'
import { useChat } from '../context/ChatContext'
import { askQuestion } from '../services/api'
import EmptyState from './EmptyState'
import Message from './Message'
import TypingIndicator from './TypingIndicator'

export default function Chat({ online }: { online: boolean | null }) {
  const {
    state,
    addMessage,
    replaceLast,
    startTemporarySession,
    endTemporarySession,
  } = useChat()
  const [input, setInput] = React.useState('')
  const [height, setHeight] = React.useState('auto')
  const [isWaiting, setIsWaiting] = React.useState(false)
  const textareaRef = React.useRef<HTMLTextAreaElement>(null)
  const endRef = React.useRef<HTMLDivElement>(null)
  const formRef = React.useRef<HTMLFormElement>(null)

  React.useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [state.messages])

  const setSuggestion = React.useCallback((question: string) => {
    setInput(question)
    textareaRef.current?.focus()
  }, [])

  const handleSubmit = React.useCallback(
    async (e: React.FormEvent) => {
      e.preventDefault()
      const q = input.trim()
      if (!q || online !== true) return

      const userMsg = {
        id: crypto.randomUUID?.() || `${Date.now()}`,
        role: 'user' as const,
        content: q,
        createdAt: Date.now(),
      }
      addMessage(userMsg)

      const placeholder = {
        id: `${Date.now()}-b`,
        role: 'assistant' as const,
        content: '',
        createdAt: Date.now(),
        sources: [] as { filename?: string | null; page?: number | null; similarity: number; distance: number; excerpt: string; doc_id?: string | null }[],
        retrieval_scores: [] as number[],
        retrieval_confidence: 0,
      }
      addMessage(placeholder)
      setInput('')
      setHeight('auto')
      setIsWaiting(true)

      try {
        const res = await askQuestion({ question: q, top_k: 5, min_score: 0, return_context: false })
        replaceLast({
          ...placeholder,
          content: res.answer,
          sources: res.sources,
          retrieval_scores: res.retrieval_scores,
          retrieval_confidence: res.retrieval_confidence,
        })
      } catch {
        replaceLast({
          ...placeholder,
          content:
            "For now Backend is down contact pranjal .",
          sources: [],
          retrieval_scores: [],
          retrieval_confidence: 0,
        })
      } finally {
        setIsWaiting(false)
      }
    },
    [input, online, addMessage, replaceLast]
  )

  return (
    <div className="flex flex-col h-full min-w-0">
      <div className="flex-1 overflow-y-auto p-6 md:p-10 scroll-smooth overscroll-behavior-contain">
        {state.messages.length === 0 && !isWaiting ? (
          <EmptyState onSuggestion={setSuggestion} />
        ) : (
          <>
            {state.messages
              .filter(
                (m) =>
                  !(
                    isWaiting &&
                    m.role === 'assistant' &&
                    m.content === ''
                  )
              )
              .map((m) => (
                <Message key={m.id} message={m} />
              ))}
            {isWaiting && (
              <div className="flex flex-col items-start gap-2 mb-4">
                <div className="max-w-[60%] rounded-lg border border-[var(--line)] bg-[var(--panel)] px-5 py-4 text-sm leading-relaxed serif text-[var(--ink)]">
                  <TypingIndicator />
                </div>
              </div>
            )}
            <div ref={textareaRef} className="h-8" />
          </>
        )}
      </div>

      <form ref={formRef} onSubmit={handleSubmit} className="border-t border-[var(--line)]">
        <div className="p-4 md:p-6">
          <div className="max-w-4xl mx-auto flex gap-3 items-end">
            {/* Send button — left on mobile (bigger), hidden on desktop. */}
            <button
              type="submit"
              className="order-1 sm:hidden btn-primary px-5 py-3 text-sm font-medium"
              disabled={!input.trim() || online !== true}
            >
              Send
            </button>

            {/* Textarea — center, flex-1. */}
            <div className="relative flex-1 order-2 min-w-0">
              <textarea
                ref={textareaRef}
                id="question"
                placeholder="Ask a question about your documents…"
                value={input}
                onChange={(e) => {
                  setInput(e.target.value)
                  const el = e.target as HTMLTextAreaElement
                  el.style.height = 'auto'
                  el.style.height = Math.min(el.scrollHeight, 120) + 'px'
                  setHeight(el.style.height)
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    formRef.current?.requestSubmit()
                  }
                }}
                disabled={online !== true}
                className="input-field text-base"
                style={{ height }}
              />
            </div>

            {/* Temp Chat — right on mobile (smaller), after textarea on desktop. */}
            {state.temporary ? (
              <button
                onClick={endTemporarySession}
                className="order-3 btn-outline px-2 py-1.5 text-[10px] text-error border-error/40 hover:bg-error/10 disabled:opacity-50"
                disabled={online !== true}
              >
                End Temp
              </button>
            ) : (
              <button
                onClick={startTemporarySession}
                className="order-3 btn-outline px-2 py-1.5 text-[10px]"
                disabled={online !== true}
              >
                Temp Chat
              </button>
            )}

            {/* Send button — desktop right side. */}
            <button
              type="submit"
              className="order-4 hidden sm:flex btn-primary items-center gap-2"
              disabled={!input.trim() || online !== true}
            >
              Ask
            </button>
          </div>
          {online === false && (
            <div className="mt-3 px-3 py-2 rounded-md bg-error/10 border border-error/20">
              <span className="flex items-center gap-2 text-[11px] font-medium text-error">
                <span className="w-1.5 h-1.5 rounded-full bg-error" /> Backend unreachable — contact <a href="mailto:pranjalsaini05858@gmail.com">Pranjal</a>
              </span>
            </div>
          )}
        </div>
      </form>
    </div>
  )
}
