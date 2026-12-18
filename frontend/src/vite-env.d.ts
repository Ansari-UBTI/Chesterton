/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string
  /** Automated tests only (Playwright): enables the `Bearer test:<email>` sign-in. Never set for production builds. */
  readonly VITE_E2E_TEST_LOGIN?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
