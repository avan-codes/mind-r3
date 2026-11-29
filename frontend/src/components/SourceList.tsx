import React from 'react'
import { FileText, ChevronDown, ChevronUp } from 'lucide-react'
import type { Source } from '../context/ChatContext'

export default function SourceList({ sources, confidence }: { sources: Source[]; confidence: number }) {
  const [collapsed, setCollapsed] = React.useState(true)

  return (
    <div className="space-y-3 pt-1">
      {/* Collapsible header with down-arrow button on the right. */}
      <div
        className="flex items-center justify-between gap-2 cursor-pointer select-none rounded-md p-1 transition-colors hover:bg-[var(--paper-soft)]/50"
        onClick={() => setCollapsed(!collapsed)}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            setCollapsed(!collapsed)
          }
        }}
      >
        <div className="flex items-center gap-2">
          <div className="w-0.5 h-3.5 bg-bronze-600 dark:bg-bronze-400 shrink-0" />
          <span className="text-[10px] font-semibold text-ink-secondary uppercase tracking-wider">
            Sources ({sources.length})
          </span>
        </div>
        {collapsed ? (
          <ChevronUp size={14} className="text-ink-muted shrink-0" />
        ) : (
          <ChevronDown size={14} className="text-ink-muted shrink-0" />
        )}
      </div>

      {!collapsed && (
        <div className="space-y-2.5">
          {sources.map((s, i) => (
            <div key={i} className="flex items-start gap-2.5 px-2">
              <div className="shrink-0 text-[10px] text-ink-muted">{i + 1}</div>
              <div className="flex-1 min-w-0">
                <div className="flex flex-wrap items-center gap-1.5 mb-1">
                  <span className="text-xs font-medium text-[var(--ink)] truncate">{s.filename || 'Unknown document'}</span>
                  {s.page != null && <span className="text-[10px] text-ink-muted">· p. {s.page}</span>}
                </div>
                {s.excerpt && (
                  <p className="text-[11.5px] text-ink-muted leading-relaxed italic">{'“' + s.excerpt.trim() + '”'}</p>
                )}
              </div>
              <div className="shrink-0 flex flex-col items-end gap-1">
                <span className="text-[10px] font-medium text-bronze-600 dark:text-bronze-400">{Math.round((s.similarity ?? 0) * 100)}% match</span>
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="mt-2 pt-2 border-t border-[var(--line)] flex items-center gap-2">
        <span className="text-[10px] font-semibold text-ink-secondary uppercase tracking-wider">Retrieval confidence</span>
        <div className="flex-1 h-1.5 bg-[var(--paper-soft)] rounded-full overflow-hidden">
          <div className="h-full bg-bronze-600 dark:bg-bronze-400" style={{ width: Math.max(0, Math.min(100, (confidence ?? 0) * 100)) + '%' }} />
        </div>
        <span className="text-[10px] font-medium text-[var(--ink)]">{Math.round((confidence ?? 0) * 100)}%</span>
      </div>
    </div>
  )
}
