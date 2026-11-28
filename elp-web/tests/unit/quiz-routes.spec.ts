import { describe, expect, it } from 'vitest'
import { quizRoutes } from '@/router/modules/quiz'
import { PERMISSIONS } from '@/router/modules/permissions'

describe('quiz route module', () => {
  it('exports learner-only routes without registering them in core', () => {
    expect(quizRoutes.map((route) => ({
      path: route.path,
      name: route.name,
      requiresAuth: route.meta?.requiresAuth,
      permissions: route.meta?.permissions,
    }))).toEqual([
      {
        path: '/quizzes',
        name: 'quiz-center',
        requiresAuth: true,
        permissions: [PERMISSIONS.quizTake],
      },
      {
        path: '/quizzes/attempts/:attemptId',
        name: 'quiz-attempt',
        requiresAuth: true,
        permissions: [PERMISSIONS.quizTake],
      },
    ])
  })
})
