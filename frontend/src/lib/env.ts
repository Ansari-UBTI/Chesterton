/** Browser-visible configuration. Sign-in settings come from the backend (GET /api/auth/config), not from here. */
export const env = {
  /** '' = same origin (the Vite dev server proxies /api to :8000). In production: the API's URL. */
  apiBaseUrl: (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, ''),
} as const
