import React from 'react'

export default function Logo({ size = 26, className = '' }: { size?: number; className?: string }) {
  return (
    <div className={`flex items-center gap-2 ${className}`}>
      <svg
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        className="shrink-0 text-[var(--ink)]"
      >
        <path d="M6 4v16" />
        <path d="M6 4l4 12" />
        <path d="M10 16v-8" />
        <path d="M10 8l4 12" />
        <path d="M14 20v-8" />
        <circle cx="6" cy="16" r="1.2" />
        <circle cx="14" cy="16" r="1.2" />
      </svg>
      <div>
        <div className="flex items-baseline gap-0.5">
          <span className="font-serif font-bold text-sm text-[var(--ink)] tracking-tight">mind</span>
          <span className="font-bold text-sm text-bronze-600 dark:text-bronze-400 tracking-tight">R3</span>
        </div>
        <div className="text-[9px] uppercase tracking-wider text-ink-muted font-medium">Research &amp; knowledge</div>
      </div>
    </div>
  )
}
