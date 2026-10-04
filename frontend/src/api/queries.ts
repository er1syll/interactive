import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from './client.ts'
import type {
  AssignmentDetail,
  AssignmentSubmissions,
  AssignmentSummary,
  Health,
  SessionOut,
  SubmissionOut,
} from './types.ts'

export const queryKeys = {
  health: ['health'] as const,
  assignments: ['assignments'] as const,
  assignment: (id: string) => ['assignments', id] as const,
  submissions: (id: string) => ['assignments', id, 'submissions'] as const,
  session: (id: string) => ['sessions', id] as const,
  submission: (id: string) => ['submissions', id] as const,
}

export function useHealth() {
  // No retry: a 503 or a refused connection is already the answer.
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: () => api<Health>('/api/health', { auth: false }),
    retry: false,
  })
}

export function useAssignments() {
  return useQuery({
    queryKey: queryKeys.assignments,
    queryFn: ({ signal }) => api<AssignmentSummary[]>('/api/assignments', { signal }),
  })
}

export function useAssignment(id: string) {
  return useQuery({
    queryKey: queryKeys.assignment(id),
    queryFn: ({ signal }) => api<AssignmentDetail>(`/api/assignments/${id}`, { signal }),
  })
}

export function useSubmissions(assignmentId: string) {
  return useQuery({
    queryKey: queryKeys.submissions(assignmentId),
    queryFn: ({ signal }) =>
      api<AssignmentSubmissions>(`/api/assignments/${assignmentId}/submissions`, { signal }),
  })
}

export function useSession(id: string | undefined) {
  return useQuery({
    queryKey: queryKeys.session(id ?? ''),
    queryFn: ({ signal }) => api<SessionOut>(`/api/sessions/${id}`, { signal }),
    enabled: Boolean(id),
  })
}

export function useSubmission(id: string) {
  return useQuery({
    queryKey: queryKeys.submission(id),
    queryFn: ({ signal }) => api<SubmissionOut>(`/api/submissions/${id}`, { signal }),
  })
}

/** Start a new attempt, or resume the active one (the API decides). */
export function useStartSession(assignmentId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () =>
      api<SessionOut>(`/api/assignments/${assignmentId}/sessions`, {
        method: 'POST',
        body: { mode: 'simulation' },
      }),
    onSuccess: (session) => {
      queryClient.setQueryData(queryKeys.session(session.id), session)
      void queryClient.invalidateQueries({ queryKey: queryKeys.assignments })
    },
  })
}
