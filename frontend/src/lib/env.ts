/** Browser-visible configuration. Only VITE_* variables exist here, and none of them are secrets. */

function real(value: string | undefined): string | undefined {
  return value && !value.includes('<') ? value : undefined
}

const clientId = real(import.meta.env.VITE_ENTRA_CLIENT_ID)
const tenantId = real(import.meta.env.VITE_ENTRA_TENANT_ID)
const apiScope = real(import.meta.env.VITE_API_SCOPE)

export const env = {
  entraClientId: clientId,
  entraTenantId: tenantId,
  apiScope,
  /** '' means same origin (Vite proxy locally). */
  apiBaseUrl: ((import.meta.env.VITE_API_BASE_URL) ?? '').replace(/\/$/, ''),
  demoMode: import.meta.env.VITE_DEMO_MODE === 'true',
  /** Dev/E2E persona sign-in. Never available in production builds. */
  testLogin: import.meta.env.VITE_E2E_TEST_MODE === 'true' && !import.meta.env.PROD,
  msalConfigured: Boolean(clientId && tenantId && apiScope),
} as const
