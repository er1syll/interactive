import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router'

import { homeFor, login, safeNext } from '../../api/auth.ts'
import { LanguageSwitch } from '../../components/LanguageSwitch.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { Notice, Spinner } from '../../components/ui/Feedback.tsx'
import { errorMessage } from '../../lib/errors.ts'
import { useAuthStore } from '../../stores/authStore.ts'

const FEATURES = ['twins', 'tutor', 'bench'] as const

const INPUT =
  'mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm ' +
  'focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20 ' +
  'dark:border-slate-700 dark:bg-slate-950'

export function LoginPage() {
  const { t } = useTranslation()
  const status = useAuthStore((s) => s.status)
  const role = useAuthStore((s) => s.user?.role)
  const [searchParams] = useSearchParams()
  const next = safeNext(searchParams.get('next'))
  const navigate = useNavigate()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  if (status === 'authenticated') return <Navigate to={next ?? homeFor(role)} replace />

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      const session = await login(email, password)
      navigate(next ?? homeFor(session.user.role), { replace: true })
    } catch (err) {
      setError(errorMessage(err, t))
      setSubmitting(false)
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <section className="hidden flex-col justify-between bg-blue-700 p-12 text-white lg:flex dark:bg-blue-950">
        <div className="flex items-center gap-2 text-lg font-semibold">
          <img src="/favicon.svg" alt="" className="h-8 w-8 rounded-md ring-1 ring-white/30" />
          {t('app.name')}
        </div>
        <div>
          <h1 className="text-3xl font-bold leading-tight">{t('home.title')}</h1>
          <p className="mt-4 max-w-md text-blue-100">{t('home.subtitle')}</p>
          <ul className="mt-10 space-y-5">
            {FEATURES.map((key) => (
              <li key={key}>
                <div className="font-semibold">{t(`home.features.${key}.title`)}</div>
                <div className="text-sm text-blue-100">{t(`home.features.${key}.text`)}</div>
              </li>
            ))}
          </ul>
        </div>
        <p className="text-xs text-blue-200">{t('app.footer')}</p>
      </section>

      <section className="flex flex-col p-6 sm:p-12">
        <div className="flex justify-end">
          <LanguageSwitch />
        </div>
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center">
          <div className="mb-8 flex items-center gap-2 font-semibold lg:hidden">
            <img src="/favicon.svg" alt="" className="h-7 w-7" />
            {t('app.name')}
          </div>
          <h2 className="text-2xl font-bold tracking-tight">{t('login.title')}</h2>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{t('login.subtitle')}</p>

          <form onSubmit={(e) => void onSubmit(e)} className="mt-8 space-y-5" noValidate>
            <label className="block text-sm font-medium">
              {t('login.email')}
              <input
                className={INPUT}
                type="email"
                name="email"
                autoComplete="username"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </label>
            <label className="block text-sm font-medium">
              {t('login.password')}
              <input
                className={INPUT}
                type="password"
                name="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </label>
            {error && <Notice tone="error">{error}</Notice>}
            <Button
              type="submit"
              className="w-full"
              disabled={submitting || !email.trim() || !password}
            >
              {submitting && <Spinner className="h-4 w-4 text-current" />}
              {t('login.submit')}
            </Button>
          </form>

          {import.meta.env.DEV && (
            <p className="mt-6 rounded-lg bg-slate-100 px-3 py-2 text-xs text-slate-600 dark:bg-slate-900 dark:text-slate-400">
              {t('login.devHint')}
            </p>
          )}
        </div>
        <div className="text-center text-xs">
          <Link to="/status" className="text-slate-500 hover:underline dark:text-slate-400">
            {t('status.title')}
          </Link>
        </div>
      </section>
    </div>
  )
}
