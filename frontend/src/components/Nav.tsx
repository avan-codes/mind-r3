import React from 'react'
import { Send, Trash2 } from 'lucide-react'
import Logo from './Logo'
import type { ChatMessage } from '../context/ChatContext'

type SessionRow = { id: string; title: string; messages: ChatMessage[] }

interface NavProps {
  mode: 'rail' | 'drawer'
  open?: boolean
  onClose?: () => void
  sessions: SessionRow[]
  currentId: string | null
  onNew: () => void
  onLoad: (id: string) => void
  onDelete: (id: string) => void
}

export default function Nav({
  mode,
  open,
  onClose,
  sessions,
  currentId,
  onNew,
  onLoad,
  onDelete,
}: NavProps) {
  const rail = mode === 'rail'
  const [clearConfirm, setClearConfirm] = React.useState(false)

  const handleClearAll = () => {
    if (clearConfirm) {
      sessions.forEach((s) => onDelete(s.id))
      setClearConfirm(false)
    } else {
      setClearConfirm(true)
    }
  }

  return (
    <div className={rail ? 'flex-1 flex flex-col min-h-0 p-4' : 'fixed inset-y-0 right-0 z-40 w-80 border-l border-[var(--line)] bg-[var(--panel)] shadow-lg flex flex-col min-h-full p-4 overflow-y-auto'}>
      {!rail && (
        <div className="flex items-center justify-between px-5 py-4 border-b border-[var(--line)]">
          <Logo size={24} />
          <button
            onClick={onClose}
            className="p-2 text-ink-muted hover:text-ink-primary rounded-md hover:bg-[var(--paper-soft)] transition-colors"
            aria-label="Close menu"
          >
            <span className="sr-only">Close menu</span>
            <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>
      )}

      {/* Single scroll lives on the parent aside; this inner area just fills it. */}
      <div className="flex-1 min-w-0 p-4 md:p-5 space-y-6">
        <section className="space-y-2">
          {/* Primary new-chat action — single button, no duplicate send icon. */}
          <button
            onClick={onNew}
            className="flex w-full items-center gap-3 btn-primary px-4 py-2.5 text-sm"
          >
            New chat <Send size={16} />
          </button>

          <h2 className="text-[11px] font-semibold text-ink-secondary uppercase tracking-wider mb-2">
            History
          </h2>
          <div className="space-y-1">
            {sessions.length === 0 && (
              <div className="text-[11px] text-ink-muted">No conversations yet.</div>
            )}
            {sessions.map((s) => {
              const active = s.id === currentId
              const last = s.messages[s.messages.length - 1]
              return (
                <button
                  key={s.id}
                  onClick={() => onLoad(s.id)}
                  className={`min-w-0 flex items-center gap-3 px-3.5 py-2.5 rounded-md text-left transition-colors ${
                    active
                      ? 'bg-[var(--paper-soft)] border border-bronze-500/40'
                      : 'text-ink-secondary hover:bg-[var(--paper-soft)] hover:text-ink-primary'
                  }`}
                >
                  <svg className="w-4 h-4 shrink-0 text-ink-muted" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <circle cx="12" cy="12" r="10" />
                    <polyline points="12 6 12 12 16 14" />
                  </svg>
                  <div className="min-w-0 flex-1 overflow-hidden">
                    <div className="text-sm font-medium text-[var(--ink)] truncate max-w-full" title={s.title || 'New chat'}>
                      {(s.title || 'New chat').slice(0, 15)}{(s.title || 'New chat').length > 15 ? '…' : ''}
                    </div>
                    {last && (
                      <div className="text-[10px] text-ink-muted truncate max-w-full" title={last.content}>
                        {last.content.slice(0, 20)}{last.content.length > 20 ? '…' : ''}
                      </div>
                    )}
                  </div>
                  <button
                    onClick={(e) => {
                      e.stopPropagation()
                      onDelete(s.id)
                    }}
                    className="p-1 text-ink-muted hover:text-error rounded-md hover:bg-error/10 transition-colors"
                    aria-label={`Delete ${s.title}`}
                  >
                    <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                      <polyline points="3 6 5 6 21 6" />
                      <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                    </svg>
                  </button>
                </button>
              )
            })}
          </div>
        </section>

        {/* Extra functionality: clear all history (two-step confirm). */}
        <section className="border-t border-[var(--line)] pt-4 space-y-2">
          <button
            onClick={handleClearAll}
            className="flex w-full items-center gap-2 px-3 py-2 text-[11px] font-medium text-error hover:bg-error/5 rounded-md transition-colors"
            aria-label={clearConfirm ? 'Confirm clear all history' : 'Clear all history'}
          >
            <Trash2 size={14} />
            {clearConfirm ? 'Confirm clear all?' : 'Clear all history'}
          </button>
        </section>
      </div>
    </div>
  )
}
