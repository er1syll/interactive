import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { PENDULUM } from '../../test/fixtures.ts'
import { ParamControls, type ParamControlsProps } from './ParamControls.tsx'

const VARIANT = { L: 1.1, b: 0, g: 9.81, theta0: 10 }

function renderControls(overrides: Partial<ParamControlsProps> = {}) {
  const onChange = vi.fn()
  render(
    <ParamControls
      twin={PENDULUM}
      values={VARIANT}
      runParams={null}
      locked={['L', 'g']}
      live={['b']}
      runActive={false}
      canControl
      onChange={onChange}
      {...overrides}
    />,
  )
  return onChange
}

describe('ParamControls', () => {
  it('builds controls from the schema and disables locked parameters', () => {
    renderControls()
    expect(screen.getByRole('slider', { name: 'String length L' })).toBeDisabled()
    expect(screen.getByRole('combobox', { name: 'Gravity g' })).toBeDisabled()
    expect(screen.getByRole('slider', { name: 'Initial angle θ₀' })).toBeEnabled()
    expect(screen.getByRole('option', { name: /9\.81 m\/s² \(Earth\)/ })).toBeInTheDocument()
  })

  it('reports slider changes snapped to the step', () => {
    const onChange = renderControls()
    fireEvent.change(screen.getByRole('slider', { name: 'Damping coefficient b' }), {
      target: { value: '0.1234' },
    })
    expect(onChange).toHaveBeenCalledWith('b', 0.1234) // no step in the fixture
  })

  it('accepts a typed value with a decimal comma and clamps it to the range', async () => {
    const onChange = renderControls()
    const box = screen.getByRole('textbox', { name: 'Initial angle θ₀' })
    await userEvent.clear(box)
    await userEvent.type(box, '400{Enter}')
    expect(onChange).toHaveBeenLastCalledWith('theta0', 170)
    await userEvent.clear(box)
    await userEvent.type(box, '12,5{Enter}')
    expect(onChange).toHaveBeenLastCalledWith('theta0', 12.5)
  })

  it('marks live and pending changes during a run', () => {
    renderControls({
      runActive: true,
      runParams: { ...VARIANT },
      values: { ...VARIANT, theta0: 45 },
    })
    expect(screen.getByText('live')).toBeInTheDocument() // b changes immediately
    expect(screen.getByText('after reset')).toBeInTheDocument() // theta0 waits for Reset
  })

  it('is fully read-only without control', () => {
    renderControls({ canControl: false })
    for (const slider of screen.getAllByRole('slider')) expect(slider).toBeDisabled()
  })
})
