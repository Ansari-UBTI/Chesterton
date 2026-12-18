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

/** OpenID scopes for sign-in. In `id_token` mode these are all we ask for (no "Expose an API" needed). */
export const OIDC_SCOPES = ['openid', 'profile', 'email']

let msal: PublicClientApplication | null = null
let mode: AuthConfig['mode'] = 'id_token'
let apiScopes: string[] = []
let bootstrap: AuthBootstrap = { status: 'unreachable', message: 'Not initialised' }

export const getMsal = (): PublicClientApplication | null => msal
export const getAuthMode = (): AuthConfig['mode'] => mode
/** Scopes to request: OpenID only (id_token mode) or the API scope (access_token mode). */
export const getScopes = (): string[] => (mode === 'access_token' ? apiScopes : OIDC_SCOPES)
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
  const { microsoft_enabled, tenant_id, client_id, api_scope, redirect_path } = bootstrap.config
  if (!microsoft_enabled || !tenant_id || !client_id) return
  if (bootstrap.config.mode === 'access_token' && !api_scope) return
  const redirectUri = `${window.location.origin}${redirect_path}`

  const instance = new PublicClientApplication({
    auth: {
      clientId: client_id,
      authority: `https://login.microsoftonline.com/${tenant_id}`,
      redirectUri,
      postLogoutRedirectUri: redirectUri,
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
  mode = bootstrap.config.mode
  apiScopes = api_scope ? [api_scope] : []
}
