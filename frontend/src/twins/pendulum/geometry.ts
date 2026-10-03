import type { Params } from '../../realtime/protocol.ts'

export const DEG = Math.PI / 180

export function pendulumShape(params: Params) {
  const L = params.L ?? 1
  const m = params.m ?? 1
  // The bob grows with mass (cube root, like a real sphere) and stays visible on long strings.
  const bobRadius = (0.03 + 0.022 * Math.cbrt(m)) * Math.sqrt(Math.max(1, L))
  return { L, m, bobRadius, idleTheta: (params.theta0 ?? 0) * DEG }
}

/** Bob position for angle theta (0 = straight down, positive = to the right). */
export function bobPosition(L: number, theta: number): [number, number] {
  return [L * Math.sin(theta), -L * Math.cos(theta)]
}
