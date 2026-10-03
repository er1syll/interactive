import { useQuery } from '@tanstack/react-query'

import { apiGet } from './client.ts'
import type { components } from './schema'

export type Health = components['schemas']['HealthOut']

export function useHealth() {
  // No retry: a 503 or a refused connection is already the answer.
  return useQuery({
    queryKey: ['health'],
    queryFn: () => apiGet<Health>('/api/health'),
    retry: false,
  })
}
