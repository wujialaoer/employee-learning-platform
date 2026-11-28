import { computed } from 'vue'

import { useUserStore } from '@/stores/user'

/**
 * 页面与组件统一的权限消费入口（P0-03B）。
 * 只读取服务端下发的权限代码并集，不在前端推断角色，
 * 也不替代后端授权：后端仍校验角色、资源归属与状态。
 */
export function usePermission() {
  const userStore = useUserStore()

  const permissions = computed(() => userStore.permissions)
  const isAuthenticated = computed(() => userStore.isAuthenticated)
  const mustChangePassword = computed(() => userStore.mustChangePassword)
  const homePath = computed(() => userStore.homePath)

  function normalize(codes: string | readonly string[]): readonly string[] {
    return typeof codes === 'string' ? [codes] : codes
  }

  function hasPermission(code: string): boolean {
    return userStore.hasPermission(code)
  }

  function hasAnyPermission(codes: string | readonly string[]): boolean {
    return userStore.hasAnyPermission(normalize(codes))
  }

  function hasAllPermissions(codes: string | readonly string[]): boolean {
    return userStore.hasAllPermissions(normalize(codes))
  }

  return {
    permissions,
    isAuthenticated,
    mustChangePassword,
    homePath,
    hasPermission,
    hasAnyPermission,
    hasAllPermissions,
  }
}

export type UsePermissionReturn = ReturnType<typeof usePermission>
