import React from 'react'
import { ChatProvider } from './context/ChatContext'
import Shell from './components/Shell'

export default function App() {
  return (
    <ChatProvider>
      <Shell />
    </ChatProvider>
  )
}
