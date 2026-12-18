import { InteractionRequiredAuthError } from '@azure/msal-browser'
import { useSyncExternalStore } from 'react'
import { getAuthMode, getMsal, getScopes } from './msal'

/** Sign-in state for the SPA: Microsoft Entra ID only (MSAL redirect flow). */

export interface AuthSnapshot {
  signedIn: boolean
  /** Display name from Microsoft (the app's own user comes from /api/me). */
  accountName: string | null
}

/**
 * Playwright-only sign-in: when the SPA is built with VITE_E2E_TEST_LOGIN=true, an email in sessionStorage
 * is sent as `Bearer test:<email>`. The backend accepts it only with E2E_TEST_MODE=true outside production.
 */
export const E2E_EMAIL_KEY = 'chesterton.e2eEmail'
function e2eEmail(): string | null {
  if (import.meta.env.VITE_E2E_TEST_LOGIN !== 'true') return null
  try {
    return sessionStorage.getItem(E2E_EMAIL_KEY)
  } catch {
    return null
  }
}

const listeners = new Set<() => void>()
let snapshot: AuthSnapshot = { signedIn: false, accountName: null }

function computeSnapshot(): AuthSnapshot {
  const testEmail = e2eEmail()
  if (testEmail) return { signedIn: true, accountName: testEmail }
  const account = getMsal()?.getActiveAccount() ?? null
  return account ? { signedIn: true, accountName: account.name ?? account.username } : { signedIn: false, accountName: null }
}

/** Re-read state (after MSAL init or sign-out). */
export function refreshAuth(): void {
  snapshot = computeSnapshot()
  for (const l of listeners) l()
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

const REFRESH_MARGIN_S = 5 * 60

/**
 * Bearer token for the API. `id_token` mode: the Microsoft-signed ID token (renewed silently when it is
 * about to expire). `access_token` mode: an access token for the API scope.
 */
export async function getAccessToken(): Promise<string | null> {
  const testEmail = e2eEmail()
  if (testEmail) return `test:${testEmail}`
  const msal = getMsal()
  const account = msal?.getActiveAccount()
  if (!msal || !account) return null
  try {
    if (getAuthMode() === 'id_token') {
      let result = await msal.acquireTokenSilent({ scopes: getScopes(), account })
      const exp = typeof result.idTokenClaims === 'object' ? (result.idTokenClaims as { exp?: number }).exp : undefined
      if (!exp || exp - Date.now() / 1000 < REFRESH_MARGIN_S) {
        result = await msal.acquireTokenSilent({ scopes: getScopes(), account, forceRefresh: true })
      }
      return result.idToken
    }
    const result = await msal.acquireTokenSilent({ scopes: getScopes(), account })
    return result.accessToken
  } catch (err) {
    if (err instanceof InteractionRequiredAuthError) {
      await msal.acquireTokenRedirect({
        scopes: getScopes(),
        account,
        state: window.location.pathname + window.location.search,
      })
      return null
    }
    throw err
  }
}

export async function signInWithMicrosoft(next = '/dashboard'): Promise<void> {
  const msal = getMsal()
  if (!msal) throw new Error('Microsoft sign-in is not set up on the server.')
  await msal.loginRedirect({ scopes: getScopes(), state: next, prompt: 'select_account' })
}

export async function signOut(): Promise<void> {
  if (e2eEmail()) {
    sessionStorage.removeItem(E2E_EMAIL_KEY)
    refreshAuth()
    return
  }
  const msal = getMsal()
  const account = msal?.getActiveAccount()
  if (msal && account) {
    await msal.logoutRedirect({ account })
    return
  }
  refreshAuth()
}
