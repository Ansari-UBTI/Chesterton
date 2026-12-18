import { InteractionRequiredAuthError } from '@azure/msal-browser'
import { useSyncExternalStore } from 'react'
import { env } from '@/lib/env'
import { apiScopes, msal } from './msal'

/**
 * Sign-in state for the SPA. Microsoft (MSAL redirect) in all environments; an additional
 * dev/E2E persona sign-in (`Bearer test:<email>`) only when VITE_E2E_TEST_MODE=true in dev builds.
 */

const TEST_EMAIL_KEY = 'chesterton.testEmail'
const listeners = new Set<() => void>()

function readTestEmail(): string | null {
  if (!env.testLogin) return null
  try {
    return sessionStorage.getItem(TEST_EMAIL_KEY)
  } catch {
    return null
  }
}

function emit(): void {
  snapshot = computeSnapshot()
  for (const l of listeners) l()
}

export interface AuthSnapshot {
  signedIn: boolean
  method: 'microsoft' | 'test' | null
  /** Display name from the identity provider (the app's own user comes from /api/me). */
  accountName: string | null
}

function computeSnapshot(): AuthSnapshot {
  const testEmail = readTestEmail()
  if (testEmail) return { signedIn: true, method: 'test', accountName: testEmail }
  const account = msal?.getActiveAccount() ?? null
  if (account) return { signedIn: true, method: 'microsoft', accountName: account.name ?? account.username }
  return { signedIn: false, method: null, accountName: null }
}

let snapshot: AuthSnapshot = { signedIn: false, method: null, accountName: null }

/** Re-read state after MSAL init. */
export function refreshAuth(): void {
  emit()
}

export function useAuth(): AuthSnapshot {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb)
      return () => listeners.delete(cb)
    },
    () => snapshot,
  )
}

export async function getAccessToken(): Promise<string | null> {
  const testEmail = readTestEmail()
  if (testEmail) return `test:${testEmail}`
  const account = msal?.getActiveAccount()
  if (!msal || !account) return null
  try {
    const result = await msal.acquireTokenSilent({ scopes: apiScopes, account })
    return result.accessToken
  } catch (err) {
    if (err instanceof InteractionRequiredAuthError) {
      await msal.acquireTokenRedirect({ scopes: apiScopes, account, state: currentPath() })
      return null
    }
    throw err
  }
}

function currentPath(): string {
  return window.location.pathname + window.location.search
}

export async function signInWithMicrosoft(next = '/dashboard'): Promise<void> {
  if (!msal) throw new Error('Microsoft sign-in is not configured for this build.')
  await msal.loginRedirect({ scopes: apiScopes, state: next, prompt: 'select_account' })
}

export function signInAsTest(email: string): void {
  if (!env.testLogin) throw new Error('Dev sign-in is disabled.')
  sessionStorage.setItem(TEST_EMAIL_KEY, email)
  emit()
}

export async function signOut(): Promise<void> {
  const wasTest = readTestEmail() !== null
  try {
    sessionStorage.removeItem(TEST_EMAIL_KEY)
  } catch {
    /* ignore */
  }
  if (!wasTest && msal?.getActiveAccount()) {
    await msal.logoutRedirect({ account: msal.getActiveAccount() })
    return
  }
  emit()
}
