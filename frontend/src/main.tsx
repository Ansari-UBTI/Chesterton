import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from '@/app'
import { initAuth } from '@/lib/auth/msal'
import { refreshAuth } from '@/lib/auth/session'
import './index.css'

async function start() {
  await initAuth()
  refreshAuth()
  const root = document.getElementById('root')
  if (!root) throw new Error('#root not found')
  createRoot(root).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
}

void start()
