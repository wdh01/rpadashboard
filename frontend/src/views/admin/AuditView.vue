<template>
  <div>
    <div class="page-head">
      <div>
        <h2>审计日志</h2>
        <p>记录登录、运行、取消和管理端增删改操作，便于追溯。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="load">刷新</el-button>
      </div>
    </div>

    <div class="filter-bar">
      <el-input v-model="filters.username" placeholder="用户名" clearable />
      <el-input v-model="filters.action" placeholder="操作类型，如 admin.flow" clearable />
      <el-date-picker
        v-model="filters.dateRange"
        type="daterange"
        range-separator="至"
        start-placeholder="开始日期"
        end-placeholder="结束日期"
        value-format="YYYY-MM-DD"
      />
      <el-input v-model="filters.q" placeholder="目标 ID / 详情关键字" clearable />
      <el-button type="primary" @click="search">查询</el-button>
      <el-button @click="reset">重置</el-button>
    </div>

    <el-card class="panel" shadow="never">
      <el-table v-loading="loading" :data="items" row-key="id" stripe>
        <el-table-column label="时间" width="170">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column prop="username" label="操作人" width="130" />
        <el-table-column label="操作" min-width="190">
          <template #default="{ row }">
            <div>{{ actionLabel(row.action) }}</div>
            <div class="mono muted">{{ row.action }}</div>
          </template>
        </el-table-column>
        <el-table-column label="目标" min-width="180">
          <template #default="{ row }">
            <span v-if="row.target_type">{{ row.target_type }}</span>
            <span v-if="row.target_id" class="mono muted"> / {{ row.target_id }}</span>
            <span v-if="!row.target_type && !row.target_id">—</span>
          </template>
        </el-table-column>
        <el-table-column prop="ip" label="IP" width="130" />
        <el-table-column label="详情" min-width="220">
          <template #default="{ row }">
            <el-button v-if="row.detail" text type="primary" size="small" @click="openDetail(row)">
              查看
            </el-button>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无审计日志" />
        </template>
      </el-table>

      <div style="display: flex; justify-content: flex-end; margin-top: 16px">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[30, 50, 100]"
          layout="total, sizes, prev, pager, next, jumper"
          background
          @current-change="load"
          @size-change="onSizeChange"
        />
      </div>
    </el-card>

    <el-dialog v-model="detailVisible" title="审计详情" width="680px">
      <div v-if="detail">
        <div class="detail-list" style="margin-bottom: 16px">
          <div class="label">时间</div>
          <div class="value">{{ formatDateTime(detail.created_at) }}</div>
          <div class="label">操作人</div>
          <div class="value">{{ detail.username || '—' }}</div>
          <div class="label">操作</div>
          <div class="value">{{ actionLabel(detail.action) }}（{{ detail.action }}）</div>
          <div class="label">目标</div>
          <div class="value">{{ detail.target_type || '—' }} / {{ detail.target_id || '—' }}</div>
          <div class="label">IP</div>
          <div class="value">{{ detail.ip || '—' }}</div>
        </div>
        <pre class="audit-detail">{{ prettyDetail }}</pre>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { computed, onMounted, reactive, ref } from 'vue'

import api, { errorMessage } from '@/api'
import type { AuditLog, Paged } from '@/types'
import { formatDateTime } from '@/utils'

const items = ref<AuditLog[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(30)
const loading = ref(false)
const detailVisible = ref(false)
const detail = ref<AuditLog | null>(null)

const filters = reactive({
  username: '',
  action: '',
  dateRange: [] as string[],
  q: '',
})

const prettyDetail = computed(() => {
  if (!detail.value?.detail) return ''
  try {
    return JSON.stringify(JSON.parse(detail.value.detail), null, 2)
  } catch {
    return detail.value.detail
  }
})

const ACTION_LABELS: Record<string, string> = {
  'auth.login': '登录成功',
  'auth.login_failed': '登录失败',
  'auth.logout': '退出登录',
  'auth.change_password': '修改密码',
  'run.submit': '提交运行',
  'run.cancel': '取消运行',
  'run.cancel_requested': '请求取消',
  'admin.department.create': '新增部门',
  'admin.department.update': '修改部门',
  'admin.department.delete': '删除部门',
  'admin.user.create': '新增账号',
  'admin.user.update': '修改账号',
  'admin.user.reset_password': '重置密码',
  'admin.user.set_flows': '分配流程',
  'admin.user.disable': '停用账号',
  'admin.executor.create': '新增执行者',
  'admin.executor.update': '修改执行者',
  'admin.executor.delete': '删除执行者',
  'admin.flow.create': '新增流程',
  'admin.flow.update': '修改流程',
  'admin.flow.delete': '删除流程',
  'admin.flow.set_permissions': '设置流程可见范围',
  'admin.flow.save_doc': '保存使用说明',
  'admin.flow.restore_doc': '恢复说明版本',
  'admin.flow.upload_image': '上传说明图片',
  'admin.flow.delete_image': '删除说明图片',
  'admin.flow.upload_attachment': '上传附件',
  'admin.flow.delete_attachment': '删除附件',
  'admin.run.cancel': '管理端停止运行',
  'admin.task_source.save': '保存执行数据配置',
  'admin.task_source.delete': '删除执行数据配置',
  'task_data.update': '修改执行数据',
  'task_data.delete': '删除执行数据',
  'admin.settings.update': '修改系统设置',
  'admin.maintenance.cleanup': '清理运行记录',
}

function actionLabel(action: string): string {
  return ACTION_LABELS[action] || action
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const params: Record<string, any> = { page: page.value, page_size: pageSize.value }
    if (filters.username.trim()) params.username = filters.username.trim()
    if (filters.action.trim()) params.action = filters.action.trim()
    if (filters.q.trim()) params.q = filters.q.trim()
    if (filters.dateRange.length === 2) {
      params.start_date = filters.dateRange[0]
      params.end_date = filters.dateRange[1]
    }
    const { data } = await api.get<Paged<AuditLog>>('/admin/audit', { params })
    items.value = data.items
    total.value = data.total
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    loading.value = false
  }
}

function search(): void {
  page.value = 1
  load()
}

function reset(): void {
  filters.username = ''
  filters.action = ''
  filters.q = ''
  filters.dateRange = []
  page.value = 1
  load()
}

function onSizeChange(): void {
  page.value = 1
  load()
}

function openDetail(row: AuditLog): void {
  detail.value = row
  detailVisible.value = true
}

onMounted(load)
</script>

<style scoped>
.audit-detail {
  margin: 0;
  padding: 14px;
  background: #0f172a;
  color: #e2e8f0;
  border-radius: 10px;
  font-size: 12px;
  line-height: 1.6;
  max-height: 50vh;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
