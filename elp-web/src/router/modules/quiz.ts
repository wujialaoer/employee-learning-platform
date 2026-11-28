import type { RouteRecordRaw } from 'vue-router'

import QuizAttemptView from '@/pages/quizzes/QuizAttemptView.vue'
import QuizCenterView from '@/pages/quizzes/QuizCenterView.vue'

import { PERMISSIONS } from './permissions'

/** P1-04 测验路由模块；由主代理在核心路由注册表中统一合并。 */
export const quizRoutes: RouteRecordRaw[] = [
  {
    path: '/quizzes',
    name: 'quiz-center',
    component: QuizCenterView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.quizTake] },
  },
  {
    path: '/quizzes/attempts/:attemptId',
    name: 'quiz-attempt',
    component: QuizAttemptView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.quizTake] },
  },
]
