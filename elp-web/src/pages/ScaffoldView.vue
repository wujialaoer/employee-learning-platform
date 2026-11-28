<script setup lang="ts">
import { ref } from 'vue'

import { getHealth } from '@/api/health'
import type { HealthData } from '@/api/types'

const health = ref<HealthData | null>(null)
const loading = ref(false)
const errorMessage = ref('')

async function checkHealth(): Promise<void> {
  loading.value = true
  errorMessage.value = ''
  try {
    health.value = await getHealth()
  } catch (error) {
    health.value = null
    errorMessage.value = error instanceof Error ? error.message : 'API 健康检查失败'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="page-stack">
    <el-alert
      title="企业员工学习平台候选版"
      type="success"
      :closable="false"
      description="P0 核心学习闭环与 P1 增强功能已实现；请使用企业分配的账号登录，人工浏览器验收仍在进行。"
    />

    <el-card>
      <template #header>企业员工学习平台</template>
      <p class="muted">Vue 3 + TypeScript + FastAPI + MariaDB + MinIO</p>
      <el-button type="primary" :loading="loading" @click="checkHealth">检查 API 健康状态</el-button>
      <el-alert v-if="errorMessage" class="spacer" :title="errorMessage" type="error" :closable="false" />
      <el-descriptions v-if="health" class="spacer" :column="1" border>
        <el-descriptions-item label="API">{{ health.status }}</el-descriptions-item>
        <el-descriptions-item label="数据库">{{ health.database }}</el-descriptions-item>
        <el-descriptions-item label="对象存储">{{ health.objectStorage }}</el-descriptions-item>
      </el-descriptions>
    </el-card>
  </section>
</template>
