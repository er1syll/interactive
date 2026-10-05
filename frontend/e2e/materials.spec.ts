import { expect, test } from '@playwright/test'

import { demoPause, login, TEACHER } from './helpers.ts'

const NOTES = `# Математический маятник

Период малых колебаний не зависит от массы груза и почти не зависит от амплитуды:
это свойство называют изохронностью.
`

// The teacher's upload is what the student's tutor cites, so these run in order.
test.describe.serial('Course materials for the tutor', () => {
  test('teacher: uploads lecture notes and they get indexed', async ({ page }) => {
    await login(page, TEACHER)
    await page.getByRole('link', { name: 'Материалы' }).click()
    await expect(page.getByRole('heading', { name: 'Материалы курсов' })).toBeVisible()

    await page.getByLabel('Файл').setInputFiles({
      name: 'lecture-pendulum.md',
      mimeType: 'text/markdown',
      buffer: Buffer.from(NOTES),
    })
    await page.getByLabel('Название (необязательно)').fill('Лекция: маятник')
    await page.getByRole('button', { name: 'Загрузить', exact: true }).click()

    const row = page.getByRole('row', { name: /Лекция: маятник/ })
    await expect(row.getByText('готов')).toBeVisible({ timeout: 20_000 })
    await expect(row.getByText(/1 фрагмент/)).toBeVisible()
    await demoPause(page, 2000)
  })

  test('student: the tutor answers with a source from the notes', async ({ page }) => {
    // The E2E server uses the offline demo model: it cites the first excerpt.
    await login(page, 'student3@example.com')
    const card = page.getByRole('article').filter({ hasText: 'Период математического маятника' })
    await card.getByRole('link', { name: 'Начать' }).click()
    await expect(page.getByRole('heading', { name: 'Материалы курса' })).toBeVisible()
    await page.getByRole('button', { name: 'Начать работу' }).click()
    await expect(page.getByText('подключено')).toBeVisible()

    await page.getByRole('button', { name: 'ИИ-тьютор' }).click()
    const tutor = page.getByRole('dialog', { name: 'ИИ-тьютор' })
    await expect(tutor.getByText('материалы курса: 1')).toBeVisible()
    await tutor.getByRole('textbox').fill('Зависит ли период от массы груза?')
    await tutor.getByRole('button', { name: 'Отправить' }).click()

    await expect(tutor.getByText('Источники')).toBeVisible()
    const source = tutor.getByRole('link', { name: /\[1\] Лекция: маятник/ })
    await expect(source).toContainText('Математический маятник')
    await demoPause(page, 2000)

    // The source opens in a new tab, inside the app (the file needs the student's sign-in).
    const [viewer] = await Promise.all([page.context().waitForEvent('page'), source.click()])
    await expect(viewer.getByRole('heading', { name: 'Лекция: маятник' })).toBeVisible()
    await expect(viewer.getByText(/изохронностью/)).toBeVisible()
    await demoPause(viewer, 2000)
  })
})
