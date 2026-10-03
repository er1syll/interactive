import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import i18n from '../i18n/index.ts'
import { PENDULUM } from '../test/fixtures.ts'
import { ParamTable } from './ParamTable.tsx'

const PARAMS = { L: 1.1, b: 0, g: 9.81, theta0: 10 }

describe('ParamTable', () => {
  it('shows values with units, enum labels and lock/live badges (English)', () => {
    render(<ParamTable twin={PENDULUM} params={PARAMS} locked={['L', 'g']} />)

    expect(screen.getByText('String length L')).toBeInTheDocument()
    expect(screen.getByText(/^1\.1 m/)).toBeInTheDocument()
    expect(screen.getByText(/^10°/)).toBeInTheDocument()
    expect(screen.getByText(/9\.81 m\/s² \(Earth\)/)).toBeInTheDocument()
    expect(screen.getAllByText('fixed')).toHaveLength(2) // L and g
    expect(screen.getByText('changes during a run')).toBeInTheDocument() // b is live
  })

  it('translates names, units and the decimal comma (Russian)', async () => {
    await i18n.changeLanguage('ru')
    try {
      render(<ParamTable twin={PENDULUM} params={PARAMS} locked={['L', 'g']} />)
      expect(screen.getByText('Длина нити L')).toBeInTheDocument()
      expect(screen.getByText(/^1,1 м/)).toBeInTheDocument()
      expect(screen.getByText(/9,81 м\/с² \(Земля\)/)).toBeInTheDocument()
    } finally {
      await i18n.changeLanguage('en')
    }
  })
})
