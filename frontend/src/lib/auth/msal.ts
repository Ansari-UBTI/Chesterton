import { EventType, PublicClientApplication, type AuthenticationResult } from '@azure/msal-browser'
import type { components } from '@/lib/api-types'
import { env } from '@/lib/env'

/**
 * Microsoft sign-in (MSAL, redirect flow). The tenant, client ID and API scope are fetched from the
 * backend at startup (GET /api/auth/config), so they are configured once, in backend/.env.
 */

export type AuthConfig = components['schemas']['AuthConfigOut']

export type AuthBootstrap =
  | { status: 'ready'; config: AuthConfig }
  | { status: 'unreachable'; message: string }

let msal: PublicClientApplication | null = null
let apiScopes: string[] = []
let bootstrap: AuthBootstrap = { status: 'unreachable', message: 'Not initialised' }

export const getMsal = (): PublicClientApplication | null => msal
export const getApiScopes = (): string[] => apiScopes
export const getAuthBootstrap = (): AuthBootstrap => bootstrap

/** Where to go after a redirect sign-in completes (carried in the MSAL `state`). */
let postLoginPath: string | null = null
export function takePostLoginPath(): string | null {
  const p = postLoginPath
  postLoginPath = null
  return p
}

async function fetchAuthConfig(): Promise<AuthBootstrap> {
  try {
    const res = await fetch(`${env.apiBaseUrl}/api/auth/config`, { headers: { Accept: 'application/json' } })
    if (!res.ok) return { status: 'unreachable', message: `The API answered ${res.status}.` }
    return { status: 'ready', config: (await res.json()) as AuthConfig }
  } catch {
    return { status: 'unreachable', message: 'The Chesterton API is not reachable.' }
  }
}

/** Call once before the first render: load sign-in config, complete a pending redirect, pick the account. */
export async function initAuth(): Promise<void> {
  bootstrap = await fetchAuthConfig()
  if (bootstrap.status !== 'ready') return
  const { microsoft_enabled, tenant_id, client_id, api_scope } = bootstrap.config
  if (!microsoft_enabled || !tenant_id || !client_id || !api_scope) return

  const instance = new PublicClientApplication({
    auth: {
      clientId: client_id,
      authority: `https://login.microsoftonline.com/${tenant_id}`,
      redirectUri: `${window.location.origin}/login`,
      postLogoutRedirectUri: `${window.location.origin}/login`,
    },
    cache: { cacheLocation: 'sessionStorage' },
  })
  await instance.initialize()
  try {
    const result: AuthenticationResult | null = await instance.handleRedirectPromise()
    if (result) {
      instance.setActiveAccount(result.account)
      if (result.state?.startsWith('/')) postLoginPath = result.state
    }
  } catch (err) {
    console.warn('Microsoft sign-in did not complete', err)
  }
  if (!instance.getActiveAccount()) {
    const [first] = instance.getAllAccounts()
    if (first) instance.setActiveAccount(first)
  }
  instance.addEventCallback((event) => {
    if (event.eventType === EventType.LOGIN_SUCCESS || event.eventType === EventType.ACQUIRE_TOKEN_SUCCESS) {
      const payload = event.payload as AuthenticationResult | null
      if (payload?.account) instance.setActiveAccount(payload.account)
    }
  })
  msal = instance
  apiScopes = [api_scope]
}
