import type { Me, TokenOut, TwinOut } from '../api/types.ts'

export const STUDENT: Me = {
  id: '11111111-1111-1111-1111-111111111111',
  email: 'student1@example.com',
  full_name: 'Aigerim Serikova',
  role: 'student',
  locale: 'ru',
  groups: [{ id: '22222222-2222-2222-2222-222222222222', name: 'VT-22-1' }],
}

export function tokenOut(token: string, user: Me = STUDENT): TokenOut {
  return { access_token: token, token_type: 'bearer', expires_in: 3600, user }
}

export function jsonResponse(
  body: unknown,
  status = 200,
  headers: Record<string, string> = {},
): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  })
}

export const PENDULUM: TwinOut = {
  key: 'pendulum',
  version: '1.0',
  name: 'Damped pendulum',
  domain: 'physics',
  signal_schema: [],
  input_schema: [],
  param_schema: {
    type: 'object',
    properties: {
      L: { type: 'number', title: 'Length', unit: 'm', minimum: 0.1, maximum: 2, default: 1 },
      b: { type: 'number', title: 'Damping', unit: 'N·m·s', minimum: 0, maximum: 0.5, default: 0.02 },
      g: {
        type: 'number',
        title: 'Gravity',
        unit: 'm/s²',
        enum: [1.62, 3.71, 9.81, 24.79],
        'x-enum-labels': ['Moon', 'Mars', 'Earth', 'Jupiter'],
        default: 9.81,
      },
      theta0: { type: 'number', title: 'Initial angle', unit: 'deg', minimum: -170, maximum: 170, default: 10 },
    },
    'x-live': ['b'],
  },
}
