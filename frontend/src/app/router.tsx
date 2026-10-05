import { createBrowserRouter, type RouteObject } from 'react-router'

import { FullPageSpinner } from '../components/ui/Feedback.tsx'
import { Layout } from './Layout.tsx'
import { NotFoundPage } from './NotFoundPage.tsx'
import { RequireAuth, RequireRole, Root, RoleHome } from './guards.tsx'

// Pages load lazily: a student never downloads teacher pages, and vice versa.
export const routes: RouteObject[] = [
  {
    element: <Root />,
    // Shown while the first page's lazy code loads.
    HydrateFallback: FullPageSpinner,
    children: [
      {
        path: '/login',
        lazy: async () => ({ Component: (await import('../features/auth/LoginPage.tsx')).LoginPage }),
      },
      {
        path: '/status',
        lazy: async () => ({
          Component: (await import('../features/status/StatusPage.tsx')).StatusPage,
        }),
      },
      {
        element: <RequireAuth />,
        children: [
          {
            element: <Layout />,
            children: [
              { index: true, element: <RoleHome /> },
              {
                // Course materials, opened from the tutor's sources and the course pages.
                path: '/documents/:documentId',
                lazy: async () => ({
                  Component: (await import('../features/materials/DocumentViewerPage.tsx')).DocumentViewerPage,
                }),
              },
              {
                // Students see their own; teachers and admins see their groups'.
                path: '/submissions/:submissionId',
                lazy: async () => ({
                  Component: (await import('../features/results/ResultsPage.tsx')).ResultsPage,
                }),
              },
              {
                element: <RequireRole roles={['student']} />,
                children: [
                  {
                    path: '/dashboard',
                    lazy: async () => ({
                      Component: (await import('../features/dashboard/DashboardPage.tsx'))
                        .DashboardPage,
                    }),
                  },
                  {
                    path: '/labs/:assignmentId',
                    lazy: async () => ({
                      Component: (await import('../features/labs/LabIntroPage.tsx')).LabIntroPage,
                    }),
                  },
                  {
                    path: '/workspace/:sessionId',
                    handle: { wide: true },
                    lazy: async () => ({
                      Component: (await import('../features/workspace/WorkspacePage.tsx'))
                        .WorkspacePage,
                    }),
                  },
                ],
              },
              {
                element: <RequireRole roles={['teacher', 'admin']} />,
                children: [
                  {
                    path: '/t/assignments',
                    lazy: async () => ({
                      Component: (await import('../features/teacher/TeacherAssignmentsPage.tsx'))
                        .TeacherAssignmentsPage,
                    }),
                  },
                  {
                    path: '/t/materials',
                    lazy: async () => ({
                      Component: (await import('../features/materials/MaterialsPage.tsx')).MaterialsPage,
                    }),
                  },
                  {
                    path: '/t/assignments/:assignmentId',
                    lazy: async () => ({
                      Component: (await import('../features/teacher/SubmissionsPage.tsx'))
                        .SubmissionsPage,
                    }),
                  },
                ],
              },
              { path: '*', element: <NotFoundPage /> },
            ],
          },
        ],
      },
    ],
  },
]

export const router = createBrowserRouter(routes)
