import type { TFunction } from 'i18next'

import { ApiError } from '../api/client.ts'

/** API messages we know, shown in the user's language instead of English. */
const KNOWN_DETAILS: Record<string, string> = {
  'No attempts left for this assignment': 'errors.noAttempts',
  'This assignment is not open yet': 'errors.notOpen',
  'Hardware mode is not available yet': 'errors.noHardware',
  'This session is no longer active': 'errors.sessionClosed',
  'The tutor is off for this assignment': 'errors.tutorOff',
  'The file is empty': 'errors.fileEmpty',
  'Only teachers can upload materials': 'errors.forbidden',
  'Wrong email or password': 'login.wrong',
}

export function errorMessage(error: unknown, t: TFunction): string {
  if (error instanceof ApiError) {
    const known = error.detail ? KNOWN_DETAILS[error.detail] : undefined
    if (known) return t(known)
    if (error.status === 429) return t('errors.tooMany', { seconds: error.retryAfter ?? 60 })
    if (error.status === 413) return t('errors.fileTooLarge')
    if (error.status === 415) return t('errors.fileType')
    if (error.status === 404) return t('errors.notFound')
    if (error.status === 403) return t('errors.forbidden')
    if (error.status >= 500) return t('errors.server')
    return error.detail ?? t('errors.generic')
  }
  if (error instanceof TypeError) return t('errors.network') // fetch couldn't connect
  return t('errors.generic')
}
