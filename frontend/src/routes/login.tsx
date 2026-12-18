import { FileTextIcon, HourglassIcon, Loader2Icon, ShieldCheckIcon, UserRoundCheckIcon } from 'lucide-react'
import { useState } from 'react'
import { Navigate, useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { SunsetHorizon } from '@/components/brand/horizon'
import { LogoMark, MicrosoftLogo } from '@/components/brand/logo'
import { Avatar } from '@/components/ui/avatar'
import { Badge } from '@/components/ui/badge'
import { takePostLoginPath } from '@/lib/auth/msal'
import { signInAsTest, signInWithMicrosoft, useAuth } from '@/lib/auth/session'
import { env } from '@/lib/env'

const VALUES = [
  { icon: UserRoundCheckIcon, title: 'An owner', text: 'Every rule has a named person who stands behind it.' },
  { icon: FileTextIcon, title: 'A reason', text: 'The original incident, memo and evidence, one click away.' },
  { icon: HourglassIcon, title: 'An expiry', text: 'Rules lapse unless someone justifies them in time.' },
]

const DEV_PERSONAS = [
  { name: 'Anand Prakash', email: 'anand.prakash@shieldgeneral.demo', title: 'Platform Admin' },
  { name: 'Priya Raman', email: 'priya.raman@shieldgeneral.demo', title: 'Underwriter' },
  { name: 'Karthik Iyer', email: 'karthik.iyer@shieldgeneral.demo', title: 'Pricing Analyst' },
  { name: 'Arjun Menon', email: 'arjun.menon@shieldgeneral.demo', title: 'Pricing Actuary' },
  { name: 'Lakshmi Narayanan', email: 'lakshmi.narayanan@shieldgeneral.demo', title: 'Head of Underwriting' },
  { name: 'Meena Krishnan', email: 'meena.krishnan@shieldgeneral.demo', title: 'Chief Actuary' },
]

function safeNext(raw: string | null): string {
  return raw && raw.startsWith('/') && !raw.startsWith('//') && !raw.startsWith('/login') ? raw : '/dashboard'
}

export function Component() {
  const { signedIn } = useAuth()
  const [params] = useSearchParams()
  const [busy, setBusy] = useState(false)
  const next = safeNext(params.get('next'))

  if (signedIn) return <Navigate to={takePostLoginPath() ?? next} replace />

  const microsoft = async () => {
    setBusy(true)
    try {
      await signInWithMicrosoft(next)
    } catch (err) {
      setBusy(false)
      toast.error('Could not start Microsoft sign-in', {
        description: err instanceof Error ? err.message : undefined,
      })
    }
  }

  return (
    <div className="grid min-h-dvh bg-background lg:grid-cols-[55fr_45fr]">
      {/* Brand side */}
      <section className="relative flex min-h-[420px] flex-col overflow-hidden text-white lg:min-h-dvh">
        <SunsetHorizon />
        <div className="relative z-10 flex flex-1 flex-col p-6 sm:p-10 lg:p-14">
          <div className="flex items-center gap-2.5">
            <LogoMark postsClassName="fill-white" />
            <span className="text-[17px] font-semibold tracking-tight">Chesterton</span>
          </div>

          <div className="mt-10 max-w-xl lg:mt-[12vh]">
            <p className="text-xs font-medium uppercase tracking-[0.18em] text-white/60">
              Shield General Insurance · Commercial Fire
            </p>
            <h1 className="mt-4 text-[2.5rem] font-semibold leading-[1.05] tracking-tight sm:text-5xl lg:text-[3.5rem]">
              Every rule is a fence.
            </h1>
            <p className="mt-4 text-lg text-white/75 sm:text-xl">Find out why it's there, or let it go.</p>

            <ul className="mt-10 hidden max-w-md flex-col gap-4 sm:flex">
              {VALUES.map(({ icon: Icon, title, text }) => (
                <li key={title} className="flex items-start gap-3.5">
                  <span className="mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-xl border border-white/15 bg-white/10 backdrop-blur-sm">
                    <Icon aria-hidden className="size-[18px] text-[#FDD08A]" />
                  </span>
                  <span>
                    <span className="block text-[15px] font-medium">{title}</span>
                    <span className="block text-sm text-white/65">{text}</span>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      {/* Sign-in side */}
      <section className="relative flex items-center justify-center px-4 py-12 sm:px-8">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 opacity-70 dark:opacity-40"
          style={{
            background:
              'radial-gradient(60% 50% at 80% 10%, color-mix(in oklab, var(--sunset-1) 18%, transparent), transparent 70%), radial-gradient(50% 40% at 10% 90%, color-mix(in oklab, var(--brand) 14%, transparent), transparent 70%)',
          }}
        />
        <div className="glass relative w-full max-w-[400px] rounded-2xl border border-border p-8 shadow-soft sm:p-10">
          <LogoMark className="size-11" />
          <h2 className="mt-6 text-2xl font-semibold tracking-tight">Sign in to Chesterton</h2>
          <p className="mt-1.5 text-sm text-muted">Use your Shield General Microsoft account.</p>

          <button
            type="button"
            onClick={() => void microsoft()}
            disabled={!env.msalConfigured || busy}
            className="mt-8 flex h-11 w-full items-center justify-center gap-3 rounded-lg border border-[#8C8C8C] bg-white text-[15px] font-semibold text-[#5E5E5E] shadow-sm transition hover:bg-[#F7F7F7] focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {busy ? <Loader2Icon aria-hidden className="size-5 animate-spin" /> : <MicrosoftLogo />}
            Sign in with Microsoft
          </button>
          {!env.msalConfigured && (
            <p className="mt-3 text-xs text-muted">
              Microsoft sign-in isn't configured for this build (set <code className="font-mono">VITE_ENTRA_*</code>).
            </p>
          )}

          {env.testLogin && (
            <div className="mt-8">
              <div className="flex items-center gap-3 text-xs text-muted">
                <span className="h-px flex-1 bg-border" />
                Local dev sign-in
                <span className="h-px flex-1 bg-border" />
              </div>
              <ul className="mt-3 grid grid-cols-2 gap-2">
                {DEV_PERSONAS.map((p) => (
                  <li key={p.email}>
                    <button
                      type="button"
                      onClick={() => signInAsTest(p.email)}
                      className="flex w-full items-center gap-2 rounded-lg border border-border bg-surface px-2 py-2 text-left transition hover:border-brand/40 hover:bg-surface-2"
                    >
                      <Avatar name={p.name} className="size-7 text-[11px]" />
                      <span className="min-w-0 leading-tight">
                        <span className="block truncate text-[13px] font-medium">{p.name.split(' ')[0]}</span>
                        <span className="block truncate text-[11px] text-muted">{p.title}</span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="mt-8 flex items-center justify-between gap-2 border-t border-border pt-5 text-xs text-muted">
            <span>Shield General Insurance</span>
            <Badge variant="outline" className="gap-1">
              <ShieldCheckIcon aria-hidden /> Demo data only
            </Badge>
          </div>
        </div>
      </section>
    </div>
  )
}
