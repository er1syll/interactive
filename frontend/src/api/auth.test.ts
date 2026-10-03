import { describe, expect, it } from 'vitest'

import { homeFor, safeNext } from './auth.ts'

describe('safeNext', () => {
  it.each([
    ['/labs/123', '/labs/123'],
    ['/workspace/abc?x=1', '/workspace/abc?x=1'],
  ])('keeps same-site path %s', (input, expected) => {
    expect(safeNext(input)).toBe(expected)
  })

  it.each([null, '', 'https://evil.example', '//evil.example', '/\\evil.example', '/login?next=/x'])(
    'rejects %s',
    (input) => {
      expect(safeNext(input)).toBeNull()
    },
  )
})

describe('homeFor', () => {
  it('sends students to their labs and others to assignments', () => {
    expect(homeFor('student')).toBe('/dashboard')
    expect(homeFor('teacher')).toBe('/t/assignments')
    expect(homeFor('admin')).toBe('/t/assignments')
  })
})
