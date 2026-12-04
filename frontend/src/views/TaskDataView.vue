<template>
  <div class="page-shell">
    <header class="topbar">
      <div class="topbar-inner">
        <div class="brand">
          <div class="brand-mark">
            <el-icon><Monitor /></el-icon>
          </div>
          <div class="brand-name">{{ auth.config.portal_name }}</div>
        </div>
        <div class="user-area">
          <ThemeToggle />
          <span class="user-chip">
            <el-icon><OfficeBuilding /></el-icon>
            {{ auth.isAdmin ? '管理员' : auth.departmentName || '未分配部门' }}
            <el-divider direction="vertical" />
            <el-icon><User /></el-icon>
            {{ auth.displayName }}
          </span>
          <el-button v-if="auth.isAdmin" text @click="router.push('/admin')">管理端</el-button>
          <el-button text @click="router.push('/')">运行流程</el-button>
          <el-button text @click="router.push('/change-password')">修改密码</el-button>
          <el-button text @click="logout">退出</el-button>
        </div>
      </div>
    </header>

    <main class="content-wrap">
      <el-alert
        v-if="error"
        :title="error"
        type="error"
        show-icon
        :closable="false"
      />

      <el-card v-loading="flowsLoading" class="control-card" shadow="never">
        <div class="task-data-head">
          <div class="field">
            <span class="field-label">选择流程</span>
            <el-select
              v-model="selectedFlowId"
              placeholder="请选择流程"
              filterable
              :disabled="flowsLoading || flows.length === 0"
            >
              <el-option
                v-for="flow in flows"
                :key="flow.id"
                :label="flow.display_name"
                :value="flow.id"
              >
                <div class="flow-option">
                  <span>{{ flow.display_name }}</span>
                  <span class="muted">{{ flow.task_display_name }}</span>
                </div>
              </el-option>
            </el-select>
          </div>
          <div class="actions">
            <el-button :loading="rowsLoading" :disabled="!meta?.configured" @click="refresh">
              刷新
            </el-button>
            <el-button :disabled="!meta?.configured || rows.length === 0" @click="exportCsv">
              <el-icon style="margin-right: 4px"><Download /></el-icon>
              导出 CSV
            </el-button>
          </div>
        </div>
        <div v-if="selectedFlow" class="control-meta">
          <span>{{ meta?.display_name || selectedFlow.task_display_name }}</span>
          <span v-if="pageState.total" class="muted">共 {{ pageState.total }} 条</span>
          <span v-if="pageState.queried_at" class="muted">
            查询时间 {{ pageState.queried_at }}
          </span>
        </div>
      </el-card>

      <el-card
        v-if="meta?.configured"
        v-loading="metaLoading || rowsLoading"
        class="panel"
        shadow="never"
      >
        <div class="filter-bar">
          <el-input
            v-if="meta.search_enabled"
            v-model="filters.q"
            class="task-search"
            placeholder="输入关键字搜索"
            clearable
            @keyup.enter="search"
          />
          <template v-for="filter in meta.filters" :key="filter.column">
            <el-select
              v-if="filter.filter_type === 'select' && filter.options.length > 0"
              v-model="filterValues[filter.column]"
              :placeholder="filter.alias"
              clearable
              filterable
            >
              <el-option
                v-for="option in filter.options"
                :key="option.value"
                :label="option.label"
                :value="option.value"
              />
            </el-select>
            <el-input
              v-else-if="filter.filter_type === 'select' || filter.filter_type === 'text'"
              v-model="filterValues[filter.column]"
              :placeholder="filter.alias"
              clearable
              @keyup.enter="search"
            />
            <el-date-picker
              v-else-if="filter.filter_type === 'date_range'"
              v-model="dateRanges[filter.column]"
              type="daterange"
              value-format="YYYY-MM-DD"
              range-separator="至"
              :start-placeholder="`${filter.alias}开始`"
              :end-placeholder="`${filter.alias}结束`"
            />
            <div v-else-if="filter.filter_type === 'number_range'" class="range-inputs">
              <el-input
                v-model="numberRanges[filter.column].from"
                placeholder="最小值"
                clearable
              />
              <span class="muted">至</span>
              <el-input
                v-model="numberRanges[filter.column].to"
                placeholder="最大值"
                clearable
              />
            </div>
          </template>
          <el-button type="primary" @click="search">查询</el-button>
          <el-button @click="resetFilters">重置</el-button>
        </div>

        <el-table
          :key="selectedFlowId"
          :data="rows"
          row-key="__key"
          stripe
          border
          :fit="false"
          :scrollbar-always-on="true"
          class="task-data-table"
          :default-sort="defaultSort"
          @header-dragend="handleHeaderDragend"
          @row-click="openDetail"
          @sort-change="handleSortChange"
        >
          <el-table-column
            v-for="column in meta.list_columns"
            :key="column.column"
            :prop="column.column"
            :label="column.alias"
            :width="columnWidth(column)"
            :align="column.align"
            :sortable="column.sortable ? 'custom' : false"
            resizable
            show-overflow-tooltip
          >
            <template #default="{ row }">
              <el-tag
                v-if="isTagColumn(column)"
                :type="tagType(column, row[column.column])"
                effect="light"
                size="small"
              >
                {{ displayValue(column, row[column.column]) }}
              </el-tag>
              <span v-else-if="column.type === 'long_text'" class="cell-ellipsis">
                {{ displayValue(column, row[column.column]) }}
              </span>
              <span v-else>{{ displayValue(column, row[column.column]) }}</span>
            </template>
          </el-table-column>
          <el-table-column
            v-if="meta.can_delete"
            label="操作"
            width="90"
            fixed="right"
            align="center"
            :resizable="false"
          >
            <template #default="{ row }">
              <el-button
                text
                type="danger"
                size="small"
                @click.stop="deleteRecord(row)"
              >
                删除
              </el-button>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="没有符合条件的数据" :image-size="80" />
          </template>
        </el-table>

        <div class="task-pagination">
          <el-pagination
            v-model:current-page="pageState.page"
            v-model:page-size="pageState.page_size"
            :page-sizes="[20, 50, 100]"
            :total="pageState.total"
            layout="total, sizes, prev, pager, next"
            background
            @current-change="handlePageChange"
            @size-change="handleSizeChange"
          />
        </div>
      </el-card>

      <el-card
        v-else-if="meta && !meta.configured"
        class="panel"
        shadow="never"
      >
        <el-empty description="该流程暂未配置执行数据，请联系管理员" :image-size="100" />
      </el-card>

      <el-card
        v-else-if="!flowsLoading && !error && flows.length === 0"
        class="panel"
        shadow="never"
      >
        <el-empty description="暂无可查看的执行数据，请联系管理员配置" :image-size="100" />
      </el-card>
    </main>

    <el-drawer
      v-model="detailVisible"
      title="执行详情"
      size="560px"
      destroy-on-close
    >
      <div v-loading="detailLoading">
        <el-alert
          title="修改前请先保证自动化程序处于停止状态！"
          type="error"
          show-icon
          :closable="false"
          style="margin-bottom: 14px"
        />
        <el-alert
          v-if="detailWarning"
          :title="detailWarning"
          type="warning"
          show-icon
          :closable="false"
          style="margin-bottom: 14px"
        />
        <el-descriptions v-if="detailRow && meta" :column="1" border>
          <el-descriptions-item
            v-for="column in meta.detail_columns"
            :key="column.column"
            :label="column.alias"
          >
            <el-tag
              v-if="isTagColumn(column)"
              :type="tagType(column, detailRow[column.column])"
              effect="light"
              size="small"
            >
              {{ displayValue(column, detailRow[column.column]) }}
            </el-tag>
            <div v-else-if="column.type === 'long_text'" class="detail-long-wrap">
              <pre class="detail-long-text">{{ displayValue(column, detailRow[column.column]) }}</pre>
              <el-button
                v-if="hasValue(detailRow[column.column])"
                text
                size="small"
                @click="copyValue(column, detailRow)"
              >
                复制
              </el-button>
            </div>
            <span v-else>{{ displayValue(column, detailRow[column.column]) }}</span>
          </el-descriptions-item>
        </el-descriptions>
      </div>
      <template #footer>
        <div class="detail-footer">
          <span v-if="editableColumns.length === 0" class="muted">
            管理员尚未配置可修改字段
          </span>
          <div class="page-actions">
            <el-button @click="detailVisible = false">关闭</el-button>
            <el-button
              type="primary"
              :disabled="editableColumns.length === 0"
              @click="openEdit"
            >
              修改
            </el-button>
            <el-button v-if="meta?.can_delete" type="danger" @click="deleteCurrent">
              删除
            </el-button>
          </div>
        </div>
      </template>
    </el-drawer>

    <el-dialog v-model="editVisible" title="修改执行数据" width="560px" destroy-on-close>
      <el-alert
        title="修改前请先保证自动化程序处于停止状态！"
        type="error"
        show-icon
        :closable="false"
        style="margin-bottom: 14px"
      />
      <el-form label-width="110px" class="task-edit-form">
        <el-form-item
          v-for="column in editableColumns"
          :key="column.column"
          :label="column.alias"
        >
          <el-select
            v-if="column.type === 'tag' && Object.keys(column.value_map || {}).length > 0"
            v-model="editForm[column.column]"
            clearable
            filterable
            style="width: 100%"
          >
            <el-option
              v-for="(option, value) in column.value_map"
              :key="value"
              :label="option.label"
              :value="String(value)"
            />
          </el-select>
          <el-input
            v-else-if="column.type === 'text'"
            v-model="editForm[column.column]"
            clearable
          />
          <el-input
            v-else-if="column.type === 'long_text'"
            v-model="editForm[column.column]"
            type="textarea"
            :rows="4"
          />
          <el-input-number
            v-else-if="column.type === 'number'"
            v-model="editForm[column.column]"
            controls-position="right"
            style="width: 100%"
          />
          <el-switch
            v-else-if="column.type === 'boolean'"
            v-model="editForm[column.column]"
          />
          <el-date-picker
            v-else-if="column.type === 'date'"
            v-model="editForm[column.column]"
            type="date"
            value-format="YYYY-MM-DD"
            style="width: 100%"
          />
          <el-date-picker
            v-else-if="column.type === 'datetime'"
            v-model="editForm[column.column]"
            type="datetime"
            value-format="YYYY-MM-DD HH:mm:ss"
            style="width: 100%"
          />
          <el-input v-else v-model="editForm[column.column]" clearable />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" :loading="editSaving" @click="saveEdit">
          保存修改
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { Download, Monitor, OfficeBuilding, User } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import api, { businessErrorMessage } from '@/api'
import ThemeToggle from '@/components/ThemeToggle.vue'
import { useAuthStore } from '@/stores/auth'
import type {
  TaskDataFlow,
  TaskDataMeta,
  TaskDataMetaColumn,
  TaskDataRow,
  TaskDataTagType,
} from '@/types'
import { copyText } from '@/utils'

const auth = useAuthStore()
const router = useRouter()

const flows = ref<TaskDataFlow[]>([])
const flowsLoading = ref(true)
const selectedFlowId = ref('')
const meta = ref<TaskDataMeta | null>(null)
const metaLoading = ref(false)
const rows = ref<TaskDataRow[]>([])
const rowsLoading = ref(false)
const error = ref('')

const filters = reactive({ q: '' })
const filterValues = reactive<Record<string, string>>({})
const dateRanges = reactive<Record<string, string[]>>({})
const numberRanges = reactive<Record<string, { from: string; to: string }>>({})
const orderBy = ref('')
const orderDir = ref('')
const columnWidths = ref<Record<string, number>>({})
const pageState = reactive({
  page: 1,
  page_size: 20,
  total: 0,
  queried_at: '',
})

const detailVisible = ref(false)
const detailLoading = ref(false)
const detailRow = ref<TaskDataRow | null>(null)
const detailWarning = ref('')

const editVisible = ref(false)
const editSaving = ref(false)
const editForm = ref<Record<string, any>>({})

const selectedFlow = computed(
  () => flows.value.find((item) => item.id === selectedFlowId.value) || null,
)

const editableColumns = computed<TaskDataMetaColumn[]>(
  () => meta.value?.edit_columns || [],
)

const defaultSort = computed(() => {
  if (!meta.value?.configured) return undefined
  const column = meta.value.default_order.column
  if (!meta.value.list_columns.some((item) => item.column === column)) return undefined
  return {
    prop: column,
    order: meta.value.default_order.direction === 'asc' ? 'ascending' : 'descending',
  }
})

function widthStorageKey(flowId: string): string {
  return `rpa_task_data_widths:${flowId}`
}

function loadColumnWidths(flowId: string): void {
  columnWidths.value = {}
  try {
    const raw = window.localStorage.getItem(widthStorageKey(flowId))
    if (!raw) return
    const parsed = JSON.parse(raw)
    if (parsed && typeof parsed === 'object') {
      columnWidths.value = parsed as Record<string, number>
    }
  } catch {
    columnWidths.value = {}
  }
}

function saveColumnWidths(): void {
  if (!selectedFlowId.value) return
  try {
    window.localStorage.setItem(
      widthStorageKey(selectedFlowId.value),
      JSON.stringify(columnWidths.value),
    )
  } catch {
    // 浏览器禁止 localStorage 时忽略，只保留当前页面宽度
  }
}

function fallbackColumnWidth(column: TaskDataMetaColumn): number {
  if (column.type === 'long_text') return 240
  if (column.type === 'datetime') return 170
  if (column.type === 'date') return 120
  if (column.type === 'number') return 100
  if (column.type === 'tag') return 100
  return 140
}

function columnWidth(column: TaskDataMetaColumn): number {
  const saved = columnWidths.value[column.column]
  if (typeof saved === 'number' && saved >= 40) return saved
  if (typeof column.width === 'number' && column.width >= 40) return column.width
  return fallbackColumnWidth(column)
}

function handleHeaderDragend(
  newWidth: number,
  _oldWidth: number,
  column: { property?: string },
): void {
  if (!column?.property) return
  columnWidths.value = {
    ...columnWidths.value,
    [column.property]: Math.max(40, Math.round(newWidth)),
  }
  saveColumnWidths()
}

function resetFilterInputs(): void {
  filters.q = ''
  for (const key of Object.keys(filterValues)) delete filterValues[key]
  for (const key of Object.keys(dateRanges)) delete dateRanges[key]
  for (const key of Object.keys(numberRanges)) delete numberRanges[key]
  orderBy.value = ''
  orderDir.value = ''
}

function prepareFilterState(): void {
  if (!meta.value?.configured) return
  for (const filter of meta.value.filters) {
    if (filter.filter_type === 'date_range') {
      dateRanges[filter.column] = []
    } else if (filter.filter_type === 'number_range') {
      numberRanges[filter.column] = { from: '', to: '' }
    } else {
      filterValues[filter.column] = ''
    }
  }
}

function buildParams(): Record<string, string | number> {
  const params: Record<string, string | number> = {
    page: pageState.page,
    page_size: pageState.page_size,
  }
  if (filters.q.trim()) params.q = filters.q.trim()
  if (orderBy.value && orderDir.value) {
    params.order_by = orderBy.value
    params.order_dir = orderDir.value
  }
  if (!meta.value?.configured) return params
  for (const filter of meta.value.filters) {
    if (filter.filter_type === 'date_range') {
      const range = dateRanges[filter.column] || []
      if (range[0]) params[`filter_${filter.column}_from`] = range[0]
      if (range[1]) params[`filter_${filter.column}_to`] = range[1]
    } else if (filter.filter_type === 'number_range') {
      const range = numberRanges[filter.column] || { from: '', to: '' }
      if (range.from) params[`filter_${filter.column}_from`] = range.from
      if (range.to) params[`filter_${filter.column}_to`] = range.to
    } else {
      const value = (filterValues[filter.column] || '').trim()
      if (value) params[`filter_${filter.column}`] = value
    }
  }
  return params
}

function taskErrorMessage(err: unknown): string {
  const detail = (err as any)?.response?.data?.detail
  const code = detail && typeof detail === 'object' ? detail.code : ''
  const message = detail && typeof detail === 'object' ? detail.message : ''
  if (code === 'task_db_error') return '执行数据服务暂时不可用，请稍后重试或联系管理员'
  if (code === 'task_source_not_configured') return '该流程暂未配置执行数据'
  if (code === 'task_source_invalid') return '执行数据配置异常，请联系管理员'
  if (code === 'task_data_not_found') return '记录不存在或已被删除'
  if (code === 'flow_running') return '流程正在运行，请先停止自动化程序后再修改或删除'
  if (code === 'field_not_editable') return '该字段不允许修改，请联系管理员'
  if (code === 'task_key_not_unique') return '该主键对应多条记录，无法修改或删除'
  if (message) return message
  return businessErrorMessage(err)
}

async function loadFlows(): Promise<void> {
  flowsLoading.value = true
  try {
    const { data } = await api.get<{ flows: TaskDataFlow[] }>('/task-data/flows')
    flows.value = data.flows
    if (!flows.value.some((item) => item.id === selectedFlowId.value)) {
      selectedFlowId.value = flows.value[0]?.id || ''
    }
  } catch (err) {
    flows.value = []
    error.value = taskErrorMessage(err)
  } finally {
    flowsLoading.value = false
  }
}

async function loadMeta(flowId: string): Promise<void> {
  metaLoading.value = true
  meta.value = null
  try {
    const { data } = await api.get<TaskDataMeta>(`/task-data/${flowId}/meta`)
    if (flowId !== selectedFlowId.value) return
    meta.value = data
    if (data.configured) {
      pageState.page_size = data.page_size || 20
      prepareFilterState()
    }
  } catch (err) {
    error.value = taskErrorMessage(err)
  } finally {
    metaLoading.value = false
  }
}

async function loadRows(): Promise<void> {
  const flowId = selectedFlowId.value
  if (!flowId || !meta.value?.configured) return
  rowsLoading.value = true
  error.value = ''
  try {
    const { data } = await api.get<{
      items: TaskDataRow[]
      total: number
      page: number
      page_size: number
      queried_at: string
    }>(`/task-data/${flowId}/rows`, { params: buildParams() })
    if (flowId !== selectedFlowId.value) return
    rows.value = data.items
    pageState.total = data.total
    pageState.page = data.page
    pageState.page_size = data.page_size
    pageState.queried_at = data.queried_at
  } catch (err) {
    rows.value = []
    pageState.total = 0
    error.value = taskErrorMessage(err)
  } finally {
    rowsLoading.value = false
  }
}

async function refresh(): Promise<void> {
  await loadRows()
}

async function search(): Promise<void> {
  pageState.page = 1
  await loadRows()
}

async function resetFilters(): Promise<void> {
  resetFilterInputs()
  prepareFilterState()
  pageState.page = 1
  await loadRows()
}

async function handlePageChange(page: number): Promise<void> {
  pageState.page = page
  await loadRows()
}

async function handleSizeChange(size: number): Promise<void> {
  pageState.page_size = size
  pageState.page = 1
  await loadRows()
}

async function handleSortChange(payload: { prop: string; order: string | null }): Promise<void> {
  if (!payload.order) {
    orderBy.value = ''
    orderDir.value = ''
  } else {
    orderBy.value = payload.prop
    orderDir.value = payload.order === 'ascending' ? 'asc' : 'desc'
  }
  pageState.page = 1
  await loadRows()
}

function hasValueMap(column: TaskDataMetaColumn): boolean {
  return Object.keys(column.value_map || {}).length > 0
}

function isTagColumn(column: TaskDataMetaColumn): boolean {
  return column.type === 'tag' || (column.type === 'number' && hasValueMap(column))
}

function displayValue(column: TaskDataMetaColumn, value: unknown): string {
  if (value === null || value === undefined || value === '') {
    return column.empty_text || '—'
  }
  if (hasValueMap(column)) {
    const item = column.value_map?.[String(value)]
    if (item?.label) return item.label
  }
  if (column.type === 'tag') {
    return String(value)
  }
  if (column.type === 'boolean') {
    return value ? '是' : '否'
  }
  return String(value)
}

function tagType(column: TaskDataMetaColumn, value: unknown): TaskDataTagType {
  const item = column.value_map?.[String(value ?? '')]
  return item?.type || 'info'
}

async function openDetail(row: TaskDataRow): Promise<void> {
  if (!meta.value?.configured) return
  const key = String(row.__key ?? row[meta.value.key_column || ''] ?? '')
  if (!key) return
  detailVisible.value = true
  detailLoading.value = true
  detailRow.value = null
  detailWarning.value = ''
  try {
    const { data } = await api.get<{
      item: TaskDataRow
      warning: string
    }>(`/task-data/${selectedFlowId.value}/rows/detail`, { params: { key } })
    detailRow.value = data.item
    detailWarning.value = data.warning || ''
  } catch (err) {
    detailVisible.value = false
    ElMessage.error(taskErrorMessage(err))
  } finally {
    detailLoading.value = false
  }
}

function hasValue(value: unknown): boolean {
  return value !== null && value !== undefined && value !== ''
}

async function copyValue(column: TaskDataMetaColumn, row: TaskDataRow): Promise<void> {
  const value = row[column.column]
  await copyText(value === null || value === undefined ? '' : String(value))
  ElMessage.success('已复制')
}

function normalizeForEdit(column: TaskDataMetaColumn, value: unknown): any {
  if (column.type === 'boolean') return Boolean(value)
  if (column.type === 'number') {
    if (value === null || value === undefined || value === '') return null
    const parsed = Number(value)
    return Number.isNaN(parsed) ? null : parsed
  }
  if (column.type === 'tag') {
    return value === null || value === undefined ? '' : String(value)
  }
  return value === null || value === undefined ? '' : String(value)
}

function isEmptyEditValue(value: unknown): boolean {
  return value === null || value === undefined || value === ''
}

function sameEditValue(left: unknown, right: unknown): boolean {
  if (isEmptyEditValue(left) && isEmptyEditValue(right)) return true
  return String(left) === String(right)
}

function openEdit(): void {
  if (!detailRow.value || editableColumns.value.length === 0) {
    ElMessage.warning('管理员尚未配置可修改字段')
    return
  }
  const values: Record<string, any> = {}
  for (const column of editableColumns.value) {
    values[column.column] = normalizeForEdit(column, detailRow.value[column.column])
  }
  editForm.value = values
  editVisible.value = true
}

async function saveEdit(): Promise<void> {
  if (!detailRow.value || !meta.value?.configured) return
  const key = String(
    detailRow.value.__key ?? detailRow.value[meta.value.key_column || ''] ?? '',
  )
  if (!key) return

  const fields: Record<string, unknown> = {}
  for (const column of editableColumns.value) {
    const current =
      editForm.value[column.column] === undefined ? null : editForm.value[column.column]
    const original = normalizeForEdit(column, detailRow.value[column.column])
    if (!sameEditValue(current, original)) {
      fields[column.column] = current
    }
  }
  if (Object.keys(fields).length === 0) {
    ElMessage.info('没有修改任何字段')
    return
  }

  editSaving.value = true
  try {
    const { data } = await api.post<{ item: TaskDataRow }>(
      `/task-data/${selectedFlowId.value}/rows/update`,
      { key, fields },
    )
    detailRow.value = data.item
    editVisible.value = false
    ElMessage.success('修改已保存')
    await loadRows()
  } catch (err) {
    ElMessage.error(taskErrorMessage(err))
  } finally {
    editSaving.value = false
  }
}

async function deleteRecord(row: TaskDataRow): Promise<void> {
  if (!meta.value?.configured || !meta.value.can_delete) return
  const key = String(row.__key ?? row[meta.value.key_column || ''] ?? '')
  if (!key) return
  try {
    await ElMessageBox.confirm(
      `确定删除记录「${key}」吗？删除后不可恢复。\n请确认自动化程序已经停止。`,
      '删除记录',
      {
        type: 'warning',
        confirmButtonText: '删除',
        cancelButtonText: '取消',
      },
    )
  } catch {
    return
  }

  try {
    await api.post(`/task-data/${selectedFlowId.value}/rows/delete`, { key })
    ElMessage.success('记录已删除')
    if (detailRow.value && String(detailRow.value.__key ?? '') === key) {
      detailVisible.value = false
    }
    if (rows.value.length === 1 && pageState.page > 1) {
      pageState.page -= 1
    }
    await loadRows()
  } catch (err) {
    ElMessage.error(taskErrorMessage(err))
  }
}

async function deleteCurrent(): Promise<void> {
  if (detailRow.value) {
    await deleteRecord(detailRow.value)
  }
}

async function exportCsv(): Promise<void> {
  if (!selectedFlowId.value || !meta.value?.configured) return
  try {
    const response = await api.get(`/task-data/${selectedFlowId.value}/export`, {
      params: buildParams(),
      responseType: 'blob',
    })
    const blob = new Blob([response.data], { type: 'text/csv;charset=utf-8' })
    const url = window.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${selectedFlow.value?.display_name || '执行数据'}-${new Date()
      .toISOString()
      .slice(0, 10)}.csv`
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    window.URL.revokeObjectURL(url)
  } catch (err) {
    let message = taskErrorMessage(err)
    const data = (err as any)?.response?.data
    if (data instanceof Blob) {
      try {
        const parsed = JSON.parse(await data.text())
        if (parsed?.detail?.message) message = parsed.detail.message
      } catch {
        // 保留通用提示
      }
    }
    ElMessage.error(message)
  }
}

async function logout(): Promise<void> {
  try {
    await ElMessageBox.confirm('确定要退出登录吗？', '退出登录', {
      type: 'warning',
      confirmButtonText: '退出',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  await auth.logout()
  await router.replace('/login')
}

watch(selectedFlowId, async (flowId) => {
  error.value = ''
  rows.value = []
  pageState.total = 0
  pageState.queried_at = ''
  detailVisible.value = false
  editVisible.value = false
  detailRow.value = null
  editForm.value = {}
  resetFilterInputs()
  loadColumnWidths(flowId)
  if (!flowId) return
  await loadMeta(flowId)
  if (meta.value?.configured) {
    pageState.page = 1
    await loadRows()
  }
})

onMounted(() => {
  loadFlows()
})
</script>
