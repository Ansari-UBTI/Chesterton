import { EventType, PublicClientApplication, type AuthenticationResult } from '@azure/msal-browser'
import { env } from '@/lib/env'

/**
 * Single-tenant MSAL instance (redirect flow). `null` when VITE_ENTRA_* are not configured.
 * Register the SPA redirect URI `<origin>/login` on the Entra app registration.
 */
export const msal: PublicClientApplication | null =
  env.msalConfigured && env.entraClientId && env.entraTenantId
    ? new PublicClientApplication({
        auth: {
          clientId: env.entraClientId,
          authority: `https://login.microsoftonline.com/${env.entraTenantId}`,
          redirectUri: `${window.location.origin}/login`,
          postLogoutRedirectUri: `${window.location.origin}/login`,
        },
        cache: { cacheLocation: 'sessionStorage' },
      })
    : null

export const apiScopes: string[] = env.apiScope ? [env.apiScope] : []

/** Where to go after a redirect sign-in completes (carried in the MSAL `state`). */
let postLoginPath: string | null = null
export function takePostLoginPath(): string | null {
  const p = postLoginPath
  postLoginPath = null
  return p
}

function remember(result: AuthenticationResult | null): void {
  if (!msal || !result) return
  msal.setActiveAccount(result.account)
  if (result.state && result.state.startsWith('/')) postLoginPath = result.state
}

/** Call once before the first render. Completes a pending redirect and picks the active account. */
export async function initMsal(): Promise<void> {
  if (!msal) return
  await msal.initialize()
  try {
    remember(await msal.handleRedirectPromise())
  } catch (err) {
    console.warn('Microsoft sign-in did not complete', err)
  }
  if (!msal.getActiveAccount()) {
    const [first] = msal.getAllAccounts()
    if (first) msal.setActiveAccount(first)
  }
  const instance = msal
  instance.addEventCallback((event) => {
    if (event.eventType === EventType.LOGIN_SUCCESS || event.eventType === EventType.ACQUIRE_TOKEN_SUCCESS) {
      const payload = event.payload as AuthenticationResult | null
      if (payload?.account) instance.setActiveAccount(payload.account)
    }
  })
}
