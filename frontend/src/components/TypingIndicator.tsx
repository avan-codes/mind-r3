import React from 'react'

export default function TypingIndicator() {
  return (
    <div className="flex items-center gap-1.5 px-5 py-2.5">
      <span className="sr-only">Typing</span>
      <span className="flex h-3 w-3 rounded-full bg-bronze-500 dark:bg-bronze-400 animate-[bounce-typing_1s_infinite]" />
      <span className="flex h-3 w-3 rounded-full bg-bronze-500 dark:bg-bronze-400 animate-[bounce-typing_1s_infinite]" style={{ animationDelay: '150ms' }} />
      <span className="flex h-3 w-3 rounded-full bg-bronze-500 dark:bg-bronze-400 animate-[bounce-typing_1s_infinite]" style={{ animationDelay: '300ms' }} />
      <span className="text-[10px] text-ink-muted ml-1.5">typing</span>
    </div>
  )
}
