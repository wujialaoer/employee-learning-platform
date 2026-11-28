<template>
  <el-result icon="info" title="404" sub-title="资源不存在或不可见。">
    <template #extra>
      <el-button type="primary" @click="$router.push('/')">返回首页</el-button>
    </template>
  </el-result>
</template>
