import React from 'react'

export default function EmptyState({ onSuggestion }: { onSuggestion: (question: string) => void }) {
  const suggestions = [
    'What does the research say about power and obedience?',
    'How do habits form?',
    'Summarize the key ideas in my documents.',
  ]

  return (
    <div className="flex flex-col items-center justify-center h-full p-10 text-center max-w-2xl mx-auto">
      <div className="w-16 h-16 rounded-lg border border-[var(--line)] bg-[var(--panel)] flex items-center justify-center mb-6 text-bronze-600 dark:text-bronze-400">
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
          <path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z" />
          <path d="M22 3h-6l4 4" />
          <path d="M22 13l-4 4" />
        </svg>
      </div>
      <h2 className="text-3xl font-bold text-[var(--ink)] mb-3 serif">Start a conversation.</h2>
      <p className="text-ink-secondary text-base leading-relaxed mb-10 max-w-xl">
        Ask anything about your indexed documents. Answers come only from your
        files, with the pages they were drawn from.
      </p>
      <div className="flex flex-col sm:flex-row gap-3 justify-center">
        {suggestions.map((q) => (
          <button
            key={q}
            onClick={() => onSuggestion(q)}
            className="btn-outline px-5 py-2.5 text-sm text-[var(--ink-secondary)] whitespace-nowrap"
          >
            {q}
          </button>
        ))}
      </div>
    </div>
  )
}
