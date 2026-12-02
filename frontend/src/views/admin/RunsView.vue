<template>
  <div>
    <div class="page-head">
      <div>
        <h2>运行记录</h2>
        <p>记录每次提交、执行者、状态和失败原因；可筛选、导出和管理端停止运行。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadRuns">刷新</el-button>
        <el-button @click="exportCsv">导出 CSV</el-button>
      </div>
    </div>

    <div class="filter-bar">
      <el-select v-model="filters.flow_id" placeholder="全部流程" clearable>
        <el-option
          v-for="flow in flows"
          :key="flow.id"
          :label="flow.display_name"
          :value="flow.id"
        />
      </el-select>
      <el-select v-model="filters.department_id" placeholder="全部部门" clearable>
        <el-option
          v-for="department in departments"
          :key="department.id"
          :label="department.name"
          :value="department.id"
        />
      </el-select>
      <el-select v-model="filters.executor_id" placeholder="全部执行者" clearable filterable>
        <el-option
          v-for="executor in executors"
          :key="executor.id"
          :label="`${executor.department_name} / ${executor.name}`"
          :value="executor.id"
        />
      </el-select>
      <el-select
        v-model="filters.statuses"
        placeholder="全部状态"
        multiple
        collapse-tags
        clearable
      >
        <el-option
          v-for="status in statusOptions"
          :key="status.value"
          :label="status.label"
          :value="status.value"
        />
      </el-select>
      <el-date-picker
        v-model="filters.dateRange"
        type="daterange"
        range-separator="至"
        start-placeholder="开始日期"
        end-placeholder="结束日期"
        value-format="YYYY-MM-DD"
      />
      <el-input v-model="filters.q" placeholder="运行名称/执行者/运行ID" clearable />
      <el-button type="primary" @click="search">查询</el-button>
      <el-button @click="resetFilters">重置</el-button>
    </div>

    <el-card class="panel" shadow="never">
      <el-table v-loading="loading" :data="items" row-key="id" stripe>
        <el-table-column label="提交时间" width="170">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column prop="flow_name" label="流程" min-width="150" />
        <el-table-column prop="department_name" label="部门" width="130" />
        <el-table-column prop="executor_name" label="执行者" width="110" />
        <el-table-column label="状态" width="105">
          <template #default="{ row }">
            <StatusTag :status="row.status" />
          </template>
        </el-table-column>
        <el-table-column label="开始时间" width="170">
          <template #default="{ row }">{{ formatDateTime(row.started_at) }}</template>
        </el-table-column>
        <el-table-column label="耗时" width="110">
          <template #default="{ row }">{{ formatDuration(row.duration_seconds) }}</template>
        </el-table-column>
        <el-table-column label="Prefect 运行 ID" min-width="180">
          <template #default="{ row }">
            <div style="display: flex; align-items: center; gap: 4px">
              <span class="mono">{{ shortId(row.prefect_flow_run_id) }}</span>
              <el-button
                v-if="row.prefect_flow_run_id"
                text
                size="small"
                @click="copy(row.prefect_flow_run_id)"
              >
                复制
              </el-button>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <div class="table-actions">
              <el-button text type="primary" size="small" @click="openDetail(row)">
                详情
              </el-button>
              <el-button
                v-if="row.is_active"
                text
                type="danger"
                size="small"
                @click="cancelRow(row)"
              >
                停止
              </el-button>
            </div>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无运行记录" />
        </template>
      </el-table>

      <div style="display: flex; justify-content: flex-end; margin-top: 16px">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[20, 50, 100]"
          layout="total, sizes, prev, pager, next, jumper"
          background
          @current-change="loadRuns"
          @size-change="onSizeChange"
        />
      </div>
    </el-card>

    <el-drawer v-model="detailVisible" title="运行详情" size="600px" destroy-on-close>
      <div v-if="detail" class="detail-list">
        <div class="label">流程</div>
        <div class="value">{{ detail.flow_name }}</div>
        <div class="label">部门 / 账号</div>
        <div class="value">{{ detail.department_name }} / {{ detail.username || '—' }}</div>
        <div class="label">执行者</div>
        <div class="value">{{ detail.executor_name || '—' }}</div>
        <template v-if="detail.parameters && Object.keys(detail.parameters).length">
          <div class="label">运行参数</div>
          <div class="value">
            <div v-for="(value, key) in detail.parameters" :key="key" class="mono">
              {{ key }} = {{ formatParamValue(value) }}
            </div>
          </div>
        </template>
        <div class="label">状态</div>
        <div class="value"><StatusTag :status="detail.status" /></div>
        <div class="label">运行名称</div>
        <div class="value mono">{{ detail.prefect_run_name || '—' }}</div>
        <div class="label">Prefect 运行 ID</div>
        <div class="value mono">{{ detail.prefect_flow_run_id || '—' }}</div>
        <div class="label">部署 ID</div>
        <div class="value mono">{{ detail.deployment_id }}</div>
        <div class="label">提交时间</div>
        <div class="value">{{ formatDateTime(detail.created_at) }}</div>
        <div class="label">开始时间</div>
        <div class="value">{{ formatDateTime(detail.started_at) }}</div>
        <div class="label">结束时间</div>
        <div class="value">{{ formatDateTime(detail.ended_at) }}</div>
        <div class="label">耗时</div>
        <div class="value">{{ formatDuration(detail.duration_seconds) }}</div>
        <div class="label">取消请求</div>
        <div class="value">{{ formatDateTime(detail.cancel_requested_at) }}</div>
      </div>

      <div v-if="detail?.state_message" class="status-message" :class="{ 'is-error': isFailure(detail.status) }">
        {{ detail.state_message }}
      </div>

      <div style="display: flex; gap: 10px; margin-top: 20px; flex-wrap: wrap">
        <el-button
          v-if="detail?.prefect_url"
          @click="windowOpen(detail.prefect_url)"
        >
          打开 Prefect 控制台
        </el-button>
        <el-button
          v-if="detail?.is_active"
          type="danger"
          plain
          :loading="cancelling"
          @click="cancelRow(detail)"
        >
          停止运行
        </el-button>
      </div>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'

import api, { errorMessage } from '@/api'
import StatusTag from '@/components/StatusTag.vue'
import type {
  AdminExecutor,
  AdminFlow,
  Department,
  Paged,
  RunInfo,
} from '@/types'
import {
  copyText,
  formatDateTime,
  formatDuration,
  statusMeta,
} from '@/utils'

const route = useRoute()
const flows = ref<AdminFlow[]>([])
const departments = ref<Department[]>([])
const executors = ref<AdminExecutor[]>([])
const items = ref<RunInfo[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)

const filters = reactive({
  flow_id: (route.query.flow_id as string) || '',
  department_id: null as number | null,
  executor_id: null as number | null,
  statuses: [] as string[],
  dateRange: [] as string[],
  q: '',
})

const detailVisible = ref(false)
const detail = ref<RunInfo | null>(null)
const cancelling = ref(false)

let autoTimer: number | undefined

const statusOptions = [
  'SCHEDULED',
  'RUNNING',
  'CANCELLING',
  'COMPLETED',
  'FAILED',
  'CANCELLED',
  'CRASHED',
].map((value) => ({ value, label: statusMeta(value).label }))

function buildParams(includePaging = true): Record<string, any> {
  const params: Record<string, any> = { sync: true }
  if (includePaging) {
    params.page = page.value
    params.page_size = pageSize.value
  }
  if (filters.flow_id) params.flow_id = filters.flow_id
  if (filters.department_id !== null) params.department_id = filters.department_id
  if (filters.executor_id !== null) params.executor_id = filters.executor_id
  if (filters.statuses.length) params.status = filters.statuses.join(',')
  if (filters.dateRange.length === 2) {
    params.start_date = filters.dateRange[0]
    params.end_date = filters.dateRange[1]
  }
  if (filters.q.trim()) params.q = filters.q.trim()
  return params
}

async function loadMetadata(): Promise<void> {
  try {
    const [flowResponse, departmentResponse, executorResponse] = await Promise.all([
      api.get<{ flows: AdminFlow[] }>('/admin/flows'),
      api.get<{ departments: Department[] }>('/admin/departments'),
      api.get<{ executors: AdminExecutor[] }>('/admin/executors'),
    ])
    flows.value = flowResponse.data.flows
    departments.value = departmentResponse.data.departments
    executors.value = executorResponse.data.executors
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}

async function loadRuns(): Promise<void> {
  if (autoTimer) window.clearTimeout(autoTimer)
  loading.value = true
  try {
    const { data } = await api.get<Paged<RunInfo>>('/admin/runs', { params: buildParams() })
    items.value = data.items
    total.value = data.total
    if (data.items.some((item) => item.is_active)) {
      autoTimer = window.setTimeout(() => {
        loadRuns()
      }, 8000)
    }
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    loading.value = false
  }
}

function search(): void {
  page.value = 1
  loadRuns()
}

function resetFilters(): void {
  filters.flow_id = ''
  filters.department_id = null
  filters.executor_id = null
  filters.statuses = []
  filters.dateRange = []
  filters.q = ''
  page.value = 1
  loadRuns()
}

function onSizeChange(): void {
  page.value = 1
  loadRuns()
}

async function openDetail(row: RunInfo): Promise<void> {
  detail.value = row
  detailVisible.value = true
  try {
    const { data } = await api.get<{ run: RunInfo }>(`/admin/runs/${row.id}`)
    detail.value = data.run
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}

async function cancelRow(row: RunInfo): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定要停止「${row.flow_name}」的这次运行吗？`,
      '停止运行',
      {
        type: 'warning',
        confirmButtonText: '停止',
        cancelButtonText: '取消',
      },
    )
  } catch {
    return
  }
  cancelling.value = true
  try {
    const { data } = await api.post<{ run: RunInfo }>(`/admin/runs/${row.id}/cancel`)
    ElMessage.success('已发送取消请求')
    if (detail.value?.id === row.id) {
      detail.value = data.run
    }
    await loadRuns()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    cancelling.value = false
  }
}

function exportCsv(): void {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(buildParams(false))) {
    if (key === 'sync') continue
    if (value !== null && value !== undefined && value !== '') {
      params.set(key, String(value))
    }
  }
  window.open(`/api/admin/runs/export?${params.toString()}`, '_blank', 'noopener')
}

async function copy(text: string): Promise<void> {
  await copyText(text)
  ElMessage.success('已复制')
}

function shortId(value: string | null): string {
  if (!value) return '—'
  return value.length > 13 ? `${value.slice(0, 8)}…${value.slice(-4)}` : value
}

function formatParamValue(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function isFailure(status: string): boolean {
  return ['FAILED', 'CRASHED'].includes((status || '').toUpperCase())
}

function windowOpen(url: string): void {
  window.open(url, '_blank', 'noopener')
}

onMounted(async () => {
  await loadMetadata()
  await loadRuns()
})

onBeforeUnmount(() => {
  if (autoTimer) window.clearTimeout(autoTimer)
})
</script>
