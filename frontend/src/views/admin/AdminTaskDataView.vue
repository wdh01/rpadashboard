<template>
  <div>
    <div class="page-head">
      <div>
        <h2>执行数据</h2>
        <p>为每个流程指定业务数据库和数据表，并配置业务端看到的字段和别名。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadData">刷新</el-button>
      </div>
    </div>

    <el-alert
      v-if="dbStatus && !dbStatus.ok"
      :title="dbStatus.error || '执行数据库不可用'"
      type="warning"
      show-icon
      :closable="false"
      style="margin-bottom: 14px"
    />

    <el-card v-loading="loading" class="panel" shadow="never">
      <el-table :data="items" row-key="flow_id" stripe>
        <el-table-column prop="flow_name" label="流程" min-width="180" />
        <el-table-column prop="deployment_name" label="部署名称" min-width="160">
          <template #default="{ row }">
            <span class="mono">{{ row.deployment_name || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="数据表" min-width="220">
          <template #default="{ row }">
            <span v-if="row.source" class="mono">
              {{ row.source.database_name }}.{{ row.source.table_name }}
            </span>
            <span v-else class="muted">未配置</span>
          </template>
        </el-table-column>
        <el-table-column label="字段数" width="90" align="center">
          <template #default="{ row }">
            {{ row.source ? row.source.column_count : '—' }}
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag
              v-if="row.source"
              :type="row.source.is_enabled ? 'success' : 'info'"
              effect="light"
              size="small"
            >
              {{ row.source.is_enabled ? '已启用' : '已停用' }}
            </el-tag>
            <el-tag v-else type="info" effect="plain" size="small">未配置</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">
            {{ row.source?.updated_at ? formatDateTime(row.source.updated_at) : '—' }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <el-button text type="primary" size="small" @click="configure(row)">
              配置
            </el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="还没有流程，请先在流程管理中添加" :image-size="80" />
        </template>
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import api, { errorMessage } from '@/api'
import type { AdminTaskSourceSummary, TaskDbStatus } from '@/types'
import { formatDateTime } from '@/utils'
import { ElMessage } from 'element-plus'

const router = useRouter()
const loading = ref(false)
const items = ref<AdminTaskSourceSummary[]>([])
const dbStatus = ref<TaskDbStatus | null>(null)

async function loadData(): Promise<void> {
  loading.value = true
  try {
    const [sources, status] = await Promise.all([
      api.get<{ flows: AdminTaskSourceSummary[] }>('/admin/task-sources'),
      api.get<TaskDbStatus>('/admin/task-db/status'),
    ])
    items.value = sources.data.flows
    dbStatus.value = status.data
  } catch (err) {
    ElMessage.error(errorMessage(err))
  } finally {
    loading.value = false
  }
}

function configure(row: AdminTaskSourceSummary): void {
  router.push({ path: `/admin/flows/${row.flow_id}`, query: { tab: 'task-data' } })
}

onMounted(loadData)
</script>
