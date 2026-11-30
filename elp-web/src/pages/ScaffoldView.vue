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
    <main class="page-stack scaffold-page">
      <header class="page-heading">
        <div class="page-heading-copy">
          <h1>企业员工学习平台</h1>
          <p>课程学习、教学管理与学习数据统计的统一入口。</p>
        </div>
        <div class="page-actions">
          <el-button type="primary" :loading="loading" @click="checkHealth">检查服务状态</el-button>
        </div>
      </header>

      <el-alert
        title="平台服务状态"
        type="info"
        :closable="false"
        description="登录状态与业务访问由服务端会话统一校验。"
      />

      <section class="surface-panel health-panel">
        <div class="panel-heading">
          <div>
            <h2>运行环境</h2>
            <p>Vue 3 + TypeScript + FastAPI + MariaDB + MinIO</p>
          </div>
        </div>
        <el-alert v-if="errorMessage" class="spacer" :title="errorMessage" type="error" :closable="false" />
        <el-descriptions v-if="health" class="spacer" :column="1" border>
          <el-descriptions-item label="API">{{ health.status }}</el-descriptions-item>
          <el-descriptions-item label="数据库">{{ health.database }}</el-descriptions-item>
          <el-descriptions-item label="对象存储">{{ health.objectStorage }}</el-descriptions-item>
        </el-descriptions>
      </section>
    </main>
</template>

<style scoped>
.health-panel {
  padding: 22px;
}

@media (max-width: 640px) {
  .health-panel {
    padding: 16px;
  }
}
</style>
