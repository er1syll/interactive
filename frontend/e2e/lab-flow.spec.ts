import { expect, test } from '@playwright/test'

import { demoPause, exactPeriod, login, ru, sessionVariant, STUDENT, TEACHER } from './helpers.ts'

// The teacher checks what the student submitted, so these run in order.
test.describe.serial('Lab 1, end to end', () => {
  let submissionUrl = ''

  test('student: run the twin, change damping live, submit, see the results', async ({ page }) => {
    await login(page, STUDENT)

    // Dashboard → lab description → workspace.
    const card = page.getByRole('article').filter({ hasText: 'Период математического маятника' })
    await expect(card.getByText('Не начата')).toBeVisible()
    await demoPause(page)
    await card.getByRole('link', { name: 'Начать' }).click()
    await expect(page.getByRole('heading', { name: 'Цели работы' })).toBeVisible()
    await demoPause(page, 2500)
    await page.getByRole('button', { name: 'Начать работу' }).click()
    await expect(page).toHaveURL(/\/workspace\//)
    const sessionId = page.url().split('/').pop()!
    await expect(page.getByText('подключено')).toBeVisible()

    // L and g come from the variant and can't be changed.
    await expect(page.getByRole('textbox', { name: 'Длина нити L' })).toBeDisabled()

    // Run, then change the damping while it runs (a live parameter).
    await page.getByRole('button', { name: /Старт/ }).click()
    await expect(page.getByText('идёт опыт')).toBeVisible()
    const damping = page.getByRole('textbox', { name: 'Коэффициент затухания b' })
    await damping.fill('0,02')
    await damping.press('Enter')
    await expect(page.getByText('сразу')).toBeVisible()
    await page.waitForTimeout(5000) // a few swings
    await page.screenshot({ path: test.info().outputPath('workspace.png') })
    await demoPause(page, 4000)

    // Stop: the measured period appears in the results.
    await page.getByRole('button', { name: /Стоп/ }).click()
    const periodRow = page.locator('dl > div').filter({ hasText: 'Период T, с' }).first()
    await expect(periodRow).toBeVisible()
    const measured = Number((await periodRow.locator('dd').innerText()).replace(',', '.'))

    const { L, g, theta0 } = await sessionVariant(page, sessionId)
    const T0 = 2 * Math.PI * Math.sqrt(L / g)
    // The measured value is the student's answer; it must match the exact formula.
    expect(Math.abs(measured - exactPeriod(L, g, theta0)) / exactPeriod(L, g, theta0)).toBeLessThan(0.002)

    const answers = page.getByRole('textbox', { name: 'Ответ' })
    await answers.nth(0).fill(ru(measured, 4))
    await answers.nth(1).fill(ru(T0))
    await answers.nth(2).fill(ru(100 * (exactPeriod(L, g, 90) / T0 - 1), 2))
    await page.getByRole('radio', { name: 'Не изменится' }).check()
    await expect(page.getByText('Сохранено')).toBeVisible()
    await demoPause(page)

    // Answers survive a reload.
    await page.reload()
    await expect(page.getByRole('textbox', { name: 'Ответ' }).nth(1)).toHaveValue(ru(T0))

    await page.getByRole('button', { name: 'Сдать работу' }).click()
    await page.getByRole('group', { name: 'Сдать работу?' }).getByRole('button', { name: 'Сдать' }).click()

    await expect(page).toHaveURL(/\/submissions\//)
    submissionUrl = new URL(page.url()).pathname
    await expect(page.getByTestId('score')).toHaveText('10 / 10')
    await expect(page.getByText('Все ответы верны!')).toBeVisible()
    await expect(page.getByText('✓ верно')).toHaveCount(4)
    // Before the due date the correct values stay hidden from students.
    await expect(page.getByText(/Правильные ответы появятся после срока сдачи/)).toBeVisible()
    await demoPause(page, 3000)

    // The dashboard shows the score.
    await page.getByRole('link', { name: 'Мои лабораторные' }).first().click()
    await expect(card.getByText('Оценена')).toBeVisible()
    await expect(card.getByText('10 / 10')).toBeVisible()
    await demoPause(page)
  })

  test('teacher: sees the score in the group table and opens the submission', async ({ page }) => {
    expect(submissionUrl).not.toBe('')
    await login(page, TEACHER)

    await page.getByRole('link', { name: /Период математического маятника/ }).click()
    const row = page.getByRole('row').filter({ hasText: STUDENT })
    await expect(row.getByText('Оценена')).toBeVisible()
    await expect(row.getByText('10 / 10')).toBeVisible()
    await expect(page.getByRole('row').filter({ hasText: 'student2@example.com' }).getByText('Не начата')).toBeVisible()
    await demoPause(page, 2500)

    await row.getByRole('link', { name: /Открыть/ }).click()
    await expect(page).toHaveURL(submissionUrl)
    await expect(page.getByTestId('score')).toHaveText('10 / 10')
    await expect(page.getByText('Правильный ответ')).toHaveCount(4)
    await expect(page.getByText('Не изменится').first()).toBeVisible()
    await demoPause(page, 3000)
  })
})

test('student: asks the AI tutor and applies its suggested experiment', async ({ page }) => {
  // The E2E server always uses the offline demo model: no paid API calls.
  await login(page, 'student2@example.com')
  const card = page.getByRole('article').filter({ hasText: 'Период математического маятника' })
  await card.getByRole('link', { name: 'Начать' }).click()
  await page.getByRole('button', { name: 'Начать работу' }).click()
  await expect(page.getByText('подключено')).toBeVisible()
  await page.getByRole('button', { name: /Старт/ }).click()
  await expect(page.getByText('идёт опыт')).toBeVisible()

  await page.getByRole('button', { name: 'ИИ-тьютор' }).click()
  const tutor = page.getByRole('dialog', { name: 'ИИ-тьютор' })
  await expect(tutor.getByText('Тьютор видит: опыт идёт')).toBeVisible()
  await demoPause(page)
  await tutor.getByRole('button', { name: 'Предложи опыт с затуханием' }).click()

  await expect(tutor.getByText(/Подсказка: измерьте время нескольких полных колебаний/)).toBeVisible()
  await expect(tutor.getByText('Предложение тьютора')).toBeVisible()
  await expect(tutor.getByText('b: 0 → 0,05')).toBeVisible()
  await demoPause(page, 2000)
  await tutor.getByRole('button', { name: 'Применить' }).click()

  await expect(tutor.getByText('Применено')).toBeVisible()
  await expect(page.getByRole('textbox', { name: 'Коэффициент затухания b' })).toHaveValue('0,05')
  await tutor.getByRole('button', { name: 'Полезный ответ', exact: true }).click()
  await expect(tutor.getByRole('button', { name: 'Полезный ответ', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await demoPause(page, 2500)
})
