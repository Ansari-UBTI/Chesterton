import { useState } from 'react'
import { Outlet, ScrollRestoration, useNavigation } from 'react-router'
import { ChatLauncher } from '@/components/ai/chat-drawer'
import { CommandPalette } from './command-palette'
import { PersonaBanner } from './persona-banner'
import { Sidebar } from './sidebar'
import { TopBar } from './top-bar'

const COLLAPSE_KEY = 'chesterton.sidebarCollapsed'

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === '1'
  } catch {
    return false
  }
}

function NavigationProgress() {
  const busy = useNavigation().state !== 'idle'
  return (
    <div
      aria-hidden
      className={`pointer-events-none fixed inset-x-0 top-0 z-[60] h-0.5 origin-left bg-sunset transition-all duration-500 ${
        busy ? 'scale-x-75 opacity-100' : 'scale-x-100 opacity-0'
      }`}
    />
  )
}

export function AppShell() {
  const [collapsed, setCollapsed] = useState(readCollapsed)
  const [searchOpen, setSearchOpen] = useState(false)

  const toggle = () =>
    setCollapsed((c) => {
      try {
        localStorage.setItem(COLLAPSE_KEY, c ? '0' : '1')
      } catch {
        /* ignore */
      }
      return !c
    })

  return (
    <div className="flex min-h-dvh">
      <NavigationProgress />
      <a
        href="#main"
        className="sr-only z-[70] rounded-md bg-brand px-3 py-2 text-brand-ink focus:not-sr-only focus:fixed focus:left-3 focus:top-3"
      >
        Skip to content
      </a>
      <Sidebar collapsed={collapsed} onToggle={toggle} />
      <div className="flex min-w-0 flex-1 flex-col">
        <PersonaBanner />
        <TopBar onOpenSearch={() => setSearchOpen(true)} />
        <main id="main" className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 md:px-6 lg:px-8 lg:py-8">
          <Outlet />
        </main>
      </div>
      <CommandPalette open={searchOpen} onOpenChange={setSearchOpen} />
      <ChatLauncher />
      <ScrollRestoration />
    </div>
  )
}
