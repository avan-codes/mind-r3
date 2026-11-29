import React from 'react'
import { Copy, CheckCircle2 } from 'lucide-react'
import type { ChatMessage, Source } from '../context/ChatContext'
import SourceList from './SourceList'

function relativeTime(ts: number): string {
  const m = Math.round((Date.now() - ts) / 60000)
  if (m < 1) return 'just now'
  if (m < 60) return m + ' min ago'
  const h = Math.round(m / 60)
  if (h < 24) return h + ' h ago'
  return new Date(ts).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
}

/** Compile basic markdown (headers, bold, italic, lists, links, blockquotes, hr, paragraphs) into React nodes. */
function inline(text: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = []
  const boldParts = text.split(/(\*\*[^*]+\*\*)/)
  for (const p of boldParts) {
    if (p.startsWith('**') && p.endsWith('**') && p.length > 4) {
      nodes.push(<strong key={p}>{inline(p.slice(2, -2))}</strong>)
    } else {
      const italicParts = p.split(/(\*[^*]+\*)/)
      for (const q of italicParts) {
        if (q.startsWith('*') && q.endsWith('*') && q.length > 2) {
          nodes.push(<em key={q}>{inline(q.slice(1, -1))}</em>)
        } else {
          const linkParts = q.split(/(\[[^\]]+\]\([^)]+\))/)
          for (const r of linkParts) {
            const m = r.match(/^\[([^\]]+)\]\(([^)]+)\)$/)
            if (m) {
              nodes.push(
                <a
                  key={r}
                  href={m[2]}
                  className="text-bronze-600 dark:text-bronze-400 underline"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {m[1]}
                </a>
              )
            } else if (r.length > 0) {
              nodes.push(r)
            }
          }
        }
      }
    }
  }
  return nodes
}

function renderMarkdown(text: string): React.ReactNode {
  const lines = text.split('\n')
  const blocks: React.ReactNode[] = []
  let i = 0
  while (i < lines.length) {
    const line = lines[i]

    // Header (#, ##, ###)
    const h = line.match(/^(#{1,3})\s+(.*)/)
    if (h) {
      const Tag = `h${h[1].length}` as keyof JSX.IntrinsicElements
      blocks.push(
        <Tag
          key={blocks.length}
          className="serif font-bold text-[var(--ink)] mb-2 mt-4 first:mt-0"
        >
          {inline(h[2])}
        </Tag>
      )
      i++
      continue
    }

    // Horizontal rule
    if (/^[-*_]{3,}\s*$/.test(line)) {
      blocks.push(<hr key={blocks.length} className="border-[var(--line)] my-6" />)
      i++
      continue
    }

    // Bullet list
    if (/^\s*[-*]\s+/.test(line)) {
      const items: React.ReactNode[] = []
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
        items.push(
          <li key={i} className="mb-1.5">
            {inline(lines[i].replace(/^\s*[-*]\s+/, ''))}
          </li>
        )
        i++
      }
      blocks.push(
        <ul key={blocks.length} className="serif list-disc list-inside text-sm text-[var(--ink)] space-y-1 mb-4">
          {items}
        </ul>
      )
      continue
    }

    // Blockquote
    if (/^\s*>\s+/.test(line)) {
      const quotes: React.ReactNode[] = []
      while (i < lines.length && /^\s*>\s+/.test(lines[i])) {
        quotes.push(
          <p
            key={i}
            className="italic text-ink-muted mb-1 border-l border-bronze-500 pl-3"
          >
            {inline(lines[i].replace(/^\s*>\s*/, ''))}
          </p>
        )
        i++
      }
      blocks.push(<blockquote key={blocks.length} className="mb-4">{quotes}</blockquote>)
      continue
    }

    // Paragraph (one or more non-empty, non-special lines)
    if (line.trim()) {
      const paras: string[] = []
      while (
        i < lines.length &&
        lines[i].trim() &&
        !/^#{1,3}\s/.test(lines[i]) &&
        !/^\s*[-*]\s+/.test(lines[i]) &&
        !/^[-*_]{3,}\s*$/.test(lines[i]) &&
        !/^\s*>\s+/.test(lines[i])
      ) {
        paras.push(lines[i])
        i++
      }
      blocks.push(
        <p key={blocks.length} className="serif text-[var(--ink)] leading-relaxed mb-4">
          {inline(paras.join(' '))}
        </p>
      )
      continue
    }

    i++ // skip blank line
  }
  return <>{blocks}</>
}

interface MessageProps { message: ChatMessage }

export default function Message({ message }: MessageProps) {
  const isUser = message.role === 'user'
  const [copied, setCopied] = React.useState(false)

  const handleCopy = async () => {
    await navigator.clipboard.writeText(message.content)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div className={`flex w-full mb-16 ${isUser ? 'flex-row-reverse' : ''}`}>
      {isUser ? (
        <div className="flex flex-col items-end gap-2">
          <div className="max-w-[72%] rounded-lg bg-bronze-600 text-white px-5 py-4 whitespace-pre-wrap text-sm leading-relaxed">
            {message.content}
          </div>
          <time className="text-[10px] text-ink-muted">{relativeTime(message.createdAt)}</time>
        </div>
      ) : (
        <div className="flex flex-col items-start gap-2">
          <div className="max-w-[82%] rounded-lg border border-[var(--line)] bg-[var(--panel)] px-5 py-4 text-sm leading-relaxed serif text-[var(--ink)]">
            {renderMarkdown(message.content)}
          </div>

          {(message.sources && message.sources.length > 0) && (
            <div className="mt-5">
              <SourceList sources={message.sources} confidence={message.retrieval_confidence ?? 0} />
            </div>
          )}

          <div className="flex items-center gap-2">
            <button
              onClick={handleCopy}
              className="p-2 text-ink-muted hover:text-ink-primary hover:bg-[var(--paper-soft)] rounded-md transition-colors"
              title="Copy"
            >
              {copied ? (
                <CheckCircle2 size={16} className="text-bronze-600 dark:text-bronze-400" />
              ) : (
                <Copy size={16} />
              )}
            </button>
            <time className="text-[10px] text-ink-muted">{relativeTime(message.createdAt)}</time>
          </div>
        </div>
      )}
    </div>
  )
}
