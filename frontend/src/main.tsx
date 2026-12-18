import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from '@/app'
import { initMsal } from '@/lib/auth/msal'
import { refreshAuth } from '@/lib/auth/session'
import './index.css'

async function start() {
  await initMsal()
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
