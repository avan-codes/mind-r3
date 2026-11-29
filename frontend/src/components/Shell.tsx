import React, { useState, useEffect, useCallback } from 'react'
import { useChat } from '../context/ChatContext'
import { healthCheck } from '../services/api'
import Logo from './Logo'
import Nav from './Nav'
import ThemeToggle from './ThemeToggle'
import Chat from './Chat'

type SessionRow = { id: string; title: string; messages: { role: string; content: string; createdAt: number }[] }

export default function Shell() {
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [online, setOnline] = useState<boolean | null>(null)

  const { state, newSession, deleteSession, loadSession } = useChat()

  useEffect(() => {
    let mounted = true
    let timer: ReturnType<typeof setInterval>

    const check = async () => {
      if (!mounted) return
      try {
        await healthCheck()
        if (!mounted) return
        setOnline(true)
      } catch {
        if (!mounted) return
        setOnline(false)
      }
    }

    check()
    timer = setInterval(check, 30000)
    return () => {
      mounted = false
      clearInterval(timer)
    }
  }, [])

  // New (empty) sessions first, then by latest message time descending.
  const sessions: SessionRow[] = Object.entries(state.sessions)
    .map(([id, messages]) => ({
      id,
      title: messages[0]?.content || 'New chat',
      messages,
    }))
    .sort((a, b) => {
      const aEmpty = a.messages.length === 0
      const bEmpty = b.messages.length === 0
      if (aEmpty !== bEmpty) return aEmpty ? -1 : 1
      return (b.messages[b.messages.length - 1]?.createdAt || 0) - (a.messages[a.messages.length - 1]?.createdAt || 0)
    })

  return (
    <div className="flex h-screen flex-col text-[var(--ink)] antialiased">
      {/* Permanent top bar — sticky, stays visible on scroll, does not disappear. */}
      <header className="sticky top-0 z-50 border-b border-[var(--line)] bg-[var(--panel)]/95 backdrop-blur-md px-4 py-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <button
              onClick={() => setDrawerOpen(true)}
              className="md:hidden p-2.5 text-ink-secondary hover:text-ink-primary rounded-md hover:bg-[var(--paper-soft)] transition-colors"
              aria-label="Open menu"
            >
              <span className="sr-only">Menu</span>
              <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                <line x1="4" y1="6" x2="20" y2="6" />
                <line x1="4" y1="12" x2="20" y2="12" />
                <line x1="4" y1="18" x2="20" y2="18" />
              </svg>
            </button>
            <Logo size={26} />
          </div>

          <div className="flex items-center gap-2">
            <ThemeToggle />
            <button
              onClick={newSession}
              className="btn-primary hidden sm:flex items-center gap-2"
              title="New chat"
            >
              New chat
            </button>
          </div>
        </div>
      </header>

      {drawerOpen && (
        <>
          <div
            className="fixed inset-0 z-30 bg-[var(--ink)]/35 backdrop-blur-sm"
            onClick={() => setDrawerOpen(false)}
            aria-hidden="true"
          />
          <Nav
            mode="drawer"
            open={drawerOpen}
            onClose={() => setDrawerOpen(false)}
            sessions={sessions}
            currentId={state.currentSessionId}
            onNew={newSession}
            onLoad={loadSession}
            onDelete={deleteSession}
          />
        </>
      )}

      <main className="flex-1 min-h-0 min-w-0 relative flex lg:flex-row">
        {/* Left panel — independent scroll (overscroll-behavior-contain keeps its scroll from moving the chat panel). Text is truncated so nothing overflows the fixed width. */}
        <aside className="hidden lg:flex w-64 flex-col border-r border-[var(--line)] bg-[var(--panel)] overflow-y-auto overscroll-behavior-contain min-h-0 max-h-full">
          <Nav
            mode="rail"
            sessions={sessions}
            currentId={state.currentSessionId}
            onNew={newSession}
            onLoad={loadSession}
            onDelete={deleteSession}
          />
        </aside>
        <div className="flex-1 min-w-0">
          <Chat online={online} />
        </div>
      </main>
    </div>
  )
}
