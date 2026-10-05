import { expect, type Page } from '@playwright/test'

export const STUDENT = 'student1@example.com'
export const TEACHER = 'teacher@example.com'

const DEMO = Boolean(process.env.E2E_DEMO)

/** In the demo recording (npm run e2e:demo), linger so viewers can follow. */
export async function demoPause(page: Page, ms = 1500): Promise<void> {
  if (DEMO) await page.waitForTimeout(ms)
}

export async function login(page: Page, email: string): Promise<void> {
  await page.goto('/login')
  await page.getByLabel('Электронная почта').fill(email)
  await page.getByLabel('Пароль').fill(process.env.E2E_PASSWORD ?? '')
  await page.getByRole('button', { name: 'Войти' }).click()
  await expect(page).not.toHaveURL(/\/login/)
}

export interface Variant {
  L: number
  g: number
  theta0: number
}

/** The variant of a session, read through the API with the page's own sign-in. */
export async function sessionVariant(page: Page, sessionId: string): Promise<Variant> {
  const refresh = await page.request.post('/api/auth/refresh')
  expect(refresh.ok()).toBe(true)
  const { access_token: token } = (await refresh.json()) as { access_token: string }
  const response = await page.request.get(`/api/sessions/${sessionId}`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  expect(response.ok()).toBe(true)
  return ((await response.json()) as { variant: { params: Variant } }).variant.params
}

/** Period of a pendulum at any amplitude: T₀ / AGM(1, cos(θ₀/2)). */
export function exactPeriod(L: number, g: number, theta0Deg: number): number {
  let a = 1
  let b = Math.cos((theta0Deg * Math.PI) / 360)
  for (let i = 0; i < 30; i++) [a, b] = [(a + b) / 2, Math.sqrt(a * b)]
  return (2 * Math.PI * Math.sqrt(L / g)) / a
}

/** A number the way a Russian-speaking student types it: "2,106". */
export function ru(value: number, digits = 3): string {
  return value.toFixed(digits).replace('.', ',')
}
