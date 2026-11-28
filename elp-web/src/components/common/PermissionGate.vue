<script setup lang="ts">
import { computed } from 'vue'

import { usePermission } from '@/composables/usePermission'

/**
 * 按钮/区块级权限门（P0-03B）。
 * `permission` 接受 API §3.1 固定权限代码（单个或数组）；
 * `mode='any'`（默认）任一命中即渲染，`mode='all'` 需全部命中。
 * 无权限时渲染 `fallback` 具名插槽（可为空）。
 * 只控制展示，不隐藏后端 403/404，也不替代服务端授权。
 */
const props = withDefaults(
  defineProps<{
    permission: string | readonly string[]
    mode?: 'any' | 'all'
  }>(),
  { mode: 'any' },
)

const { hasAnyPermission, hasAllPermissions } = usePermission()

const allowed = computed(() =>
  props.mode === 'all'
    ? hasAllPermissions(props.permission)
    : hasAnyPermission(props.permission),
)
</script>

<template>
  <slot v-if="allowed" />
  <slot v-else name="fallback" />
</template>
