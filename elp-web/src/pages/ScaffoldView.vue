<script setup lang="ts">
import { ref } from 'vue'

import { getHealth } from '@/api/health'
import type { HealthData } from '@/api/types'

const health = ref<HealthData | null>(null)
const loading = ref(false)
const errorMessage = ref('')

function healthLabel(value: 'UP' | 'DOWN' | undefined): string {
  if (value === 'UP') return '正常'
  if (value === 'DOWN') return '异常'
  return '检查中…'
}

function healthPillClass(value: 'UP' | 'DOWN' | undefined): string {
  if (value === 'UP') return 'ok'
  if (value === 'DOWN') return 'err'
  return 'run'
}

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
  <main class="state-page" aria-labelledby="scaffold-title">
    <section class="state-card ui-card">
      <span class="state-icon state-icon--ok" aria-hidden="true">✓</span>
      <span class="state-code">平台服务状态</span>
      <h1 id="scaffold-title">企业员工学习平台</h1>
      <p class="state-description">
        课程学习、教学管理与学习数据统计的统一入口。登录状态与业务访问由服务端会话统一校验。
      </p>
      <p class="state-hint">运行环境：Vue 3 + TypeScript + FastAPI + MariaDB + MinIO</p>

      <div class="health-list">
        <div class="health-row">
          <span>API</span>
          <span class="ui-pill" :class="healthPillClass(health?.status)">{{ healthLabel(health?.status) }}</span>
        </div>
        <div class="health-row">
          <span>数据库</span>
          <span class="ui-pill" :class="healthPillClass(health?.database)">{{ healthLabel(health?.database) }}</span>
        </div>
        <div class="health-row">
          <span>对象存储</span>
          <span class="ui-pill" :class="healthPillClass(health?.objectStorage)">{{ healthLabel(health?.objectStorage) }}</span>
        </div>
      </div>

      <p v-if="errorMessage" class="state-error" role="alert">{{ errorMessage }}</p>

      <div class="state-actions">
        <el-button type="primary" :loading="loading" @click="checkHealth">检查服务状态</el-button>
      </div>
    </section>
  </main>
</template>

<style scoped>
.state-page {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: calc(100vh - 280px);
  padding: 32px 16px;
}

.state-card {
  width: min(620px, 100%);
  padding: 32px 36px;
  text-align: center;
}

.state-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 56px;
  height: 56px;
  border-radius: 50%;
  background: var(--elp-primary-soft);
  color: var(--elp-primary);
  font-size: 18px;
  font-weight: 600;
}

.state-icon--ok {
  background: var(--elp-success-soft);
  color: var(--elp-success);
}

.state-code {
  display: block;
  margin-top: 14px;
  color: var(--elp-muted);
  font-size: 12px;
  letter-spacing: 2px;
}

.state-card h1 {
  margin: 8px 0 0;
  color: var(--elp-text);
  font-size: 20px;
  font-weight: 600;
}

.state-description {
  margin: 10px 0 0;
  color: var(--elp-muted);
  font-size: 13px;
  line-height: 1.8;
}

.state-hint {
  margin: 8px auto 0;
  max-width: 440px;
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.8;
}

.health-list {
  margin: 18px auto 0;
  max-width: 320px;
  text-align: left;
}

.health-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 9px 0;
  border-bottom: 1px dashed var(--elp-hairline);
  color: var(--elp-text-secondary);
  font-size: 13px;
}

.health-row:last-child {
  border-bottom: 0;
}

.state-error {
  margin: 12px 0 0;
  color: var(--elp-danger);
  font-size: 12px;
}

.state-actions {
  display: flex;
  justify-content: center;
  gap: 10px;
  margin-top: 22px;
}

@media (max-width: 520px) {
  .state-card {
    padding: 28px 20px;
  }
}
</style>
