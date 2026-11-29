import React from 'react'

export default function StatusDot({ online, label }: { online: boolean | null; label: string }) {
  const status = online == null ? 'muted' : online ? 'ok' : 'bad'
  return (
    <span className="flex items-center gap-2 text-[11px] font-medium text-ink-secondary">
      <span
        className="w-2 h-2 rounded-full border border-[var(--line)]"
        style={{
          backgroundColor:
            status === 'ok'
              ? 'var(--success)'
              : status === 'bad'
                ? 'var(--error)'
                : 'var(--muted)',
        }}
      />
      {label}
    </span>
  )
}
