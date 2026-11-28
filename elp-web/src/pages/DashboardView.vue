<script setup lang="ts">
import { computed } from 'vue'

import { useUserStore } from '@/stores/user'

const userStore = useUserStore()
const displayName = computed(() => userStore.user?.displayName || '当前用户')
</script>

<template>
  <el-card>
    <template #header>工作台脚手架</template>
    <p>欢迎，{{ displayName }}。</p>
    <p class="muted">角色工作台将在对应 P0 业务任务中实现。</p>
  </el-card>
</template>
