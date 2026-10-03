import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'
import { afterEach, beforeAll } from 'vitest'

import i18n from '../i18n/index.ts'
import { useAuthStore } from '../stores/authStore.ts'

beforeAll(async () => {
  await i18n.changeLanguage('en')
})

afterEach(() => {
  cleanup()
  useAuthStore.setState({ status: 'unknown', token: null, user: null })
})
