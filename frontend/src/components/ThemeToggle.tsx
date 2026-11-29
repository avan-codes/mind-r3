import React, { useEffect, useState } from 'react'
import { Moon, Sun } from 'lucide-react'

export default function ThemeToggle() {
  const [dark, setDark] = useState(() => {
    if (typeof localStorage === 'undefined') return false
    const saved = localStorage.getItem('mind-r3-theme')
    if (saved) return saved === 'dark'
    return window.matchMedia('(prefers-color-scheme: dark)').matches
  })

  useEffect(() => {
    const root = window.document.documentElement
    if (dark) root.classList.add('dark')
    else root.classList.remove('dark')
    try {
      localStorage.setItem('mind-r3-theme', dark ? 'dark' : 'light')
    } catch {
      /* noop */
    }
  }, [dark])

  return (
    <button
      onClick={() => setDark((prev) => !prev)}
      className="btn-ghost p-2.5"
      aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'}
      title={dark ? 'Dark mode' : 'Light mode'}
    >
      {dark ? (
        <Sun size={17} className="text-bronze-500 dark:text-bronze-400" />
      ) : (
        <Moon size={17} className="text-ink-muted" />
      )}
      <span className="sr-only">{dark ? 'Dark mode' : 'Light mode'}</span>
    </button>
  )
}
