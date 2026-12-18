import { InteractionRequiredAuthError } from '@azure/msal-browser'
import { useSyncExternalStore } from 'react'
import { getApiScopes, getMsal } from './msal'

/** Sign-in state for the SPA: Microsoft Entra ID only (MSAL redirect flow). */

export interface AuthSnapshot {
  signedIn: boolean
  /** Display name from Microsoft (the app's own user comes from /api/me). */
  accountName: string | null
}

const listeners = new Set<() => void>()
let snapshot: AuthSnapshot = { signedIn: false, accountName: null }

function computeSnapshot(): AuthSnapshot {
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

export async function getAccessToken(): Promise<string | null> {
  const msal = getMsal()
  const account = msal?.getActiveAccount()
  if (!msal || !account) return null
  try {
    const result = await msal.acquireTokenSilent({ scopes: getApiScopes(), account })
    return result.accessToken
  } catch (err) {
    if (err instanceof InteractionRequiredAuthError) {
      await msal.acquireTokenRedirect({
        scopes: getApiScopes(),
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
  await msal.loginRedirect({ scopes: getApiScopes(), state: next, prompt: 'select_account' })
}

export async function signOut(): Promise<void> {
  const msal = getMsal()
  const account = msal?.getActiveAccount()
  if (msal && account) {
    await msal.logoutRedirect({ account })
    return
  }
  refreshAuth()
}
