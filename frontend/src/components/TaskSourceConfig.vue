<template>
  <div v-loading="loading">
    <el-alert
      v-if="dbStatus && !dbStatus.ok"
      :title="dbStatus.error || '执行数据库不可用'"
      type="warning"
      show-icon
      :closable="false"
      style="margin-bottom: 14px"
    />

    <div class="task-source-toolbar">
      <div class="muted">
        这里只读取 MySQL，不会修改业务数据。字段别名、显示范围和筛选方式会直接作用于业务端。
      </div>
      <div class="page-actions">
        <el-button :disabled="!canUseDb" @click="autoGenerate">
          自动生成字段配置
        </el-button>
        <el-button :disabled="!canUseDb" :loading="previewing" @click="previewConfig">
          预览
        </el-button>
        <el-button
          type="primary"
          :disabled="!canUseDb"
          :loading="saving"
          @click="saveConfig"
        >
          保存配置
        </el-button>
        <el-button
          type="danger"
          plain
          :disabled="!source?.configured"
          @click="removeConfig"
        >
          删除配置
        </el-button>
      </div>
    </div>

    <el-form label-width="110px" class="task-source-form" style="max-width: 980px">
      <el-form-item label="启用执行数据">
        <div style="display: flex; align-items: center; gap: 12px">
          <el-switch v-model="form.is_enabled" />
          <span class="form-tip">关闭后业务端看不到该流程的数据</span>
        </div>
      </el-form-item>
      <el-form-item label="业务显示名">
        <el-input v-model="form.display_name" maxlength="100" show-word-limit />
      </el-form-item>
      <el-form-item label="数据库">
        <el-select
          v-model="form.database_name"
          filterable
          allow-create
          default-first-option
          placeholder="选择或输入数据库名"
          :loading="databasesLoading"
          style="width: 100%"
          @change="onDatabaseChange"
        >
          <el-option v-for="name in databases" :key="name" :label="name" :value="name" />
        </el-select>
      </el-form-item>
      <el-form-item label="数据表">
        <el-select
          v-model="form.table_name"
          filterable
          allow-create
          default-first-option
          placeholder="选择数据表"
          :disabled="!form.database_name"
          :loading="tablesLoading"
          style="width: 100%"
          @change="onTableChange"
        >
          <el-option
            v-for="table in tables"
            :key="table.name"
            :label="table.comment ? `${table.name}（${table.comment}）` : table.name"
            :value="table.name"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="主键字段">
        <el-select
          v-model="form.key_column"
          filterable
          placeholder="用于打开详情，建议选择唯一字段"
          :disabled="tableColumns.length === 0"
          style="width: 100%"
        >
          <el-option
            v-for="column in tableColumns"
            :key="column.name"
            :label="column.comment ? `${column.name}（${column.comment}）` : column.name"
            :value="column.name"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="默认排序">
        <div class="task-source-inline">
          <el-select
            v-model="form.default_order_column"
            clearable
            placeholder="默认按主键排序"
            style="min-width: 220px"
          >
            <el-option
              v-for="column in sortedColumns"
              :key="column.column"
              :label="column.alias"
              :value="column.column"
            />
          </el-select>
          <el-select v-model="form.default_order_direction" style="width: 110px">
            <el-option label="降序" value="desc" />
            <el-option label="升序" value="asc" />
          </el-select>
          <span class="form-tip">排序字段必须在下方字段配置中</span>
        </div>
      </el-form-item>
      <el-form-item label="每页条数">
        <el-input-number v-model="form.page_size" :min="1" :max="100" />
      </el-form-item>
    </el-form>

    <div class="page-head" style="margin: 8px 0 10px">
      <div>
        <h3 style="margin: 0; font-size: 16px; color: var(--app-heading)">字段显示</h3>
        <p class="muted" style="margin: 4px 0 0">
          至少选择一个“列表显示”和“详情显示”字段；别名会显示在业务端表头和详情中。勾选“可修改”后，业务端详情中可编辑该字段，主键字段不可修改。
        </p>
      </div>
      <span class="muted">{{ form.columns.length }} 个字段</span>
    </div>

    <div class="config-table-wrap">
      <el-table :data="sortedColumns" row-key="column" size="small" class="config-table">
        <el-table-column prop="column" label="字段" width="150" fixed>
          <template #default="{ row }">
            <div class="field-name">{{ row.column }}</div>
            <div class="form-tip">{{ columnComment(row.column) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="别名" width="150">
          <template #default="{ row }">
            <el-input v-model="row.alias" size="small" maxlength="100" />
          </template>
        </el-table-column>
        <el-table-column label="列表" width="72" align="center">
          <template #default="{ row }">
            <el-switch v-model="row.visible_list" size="small" />
          </template>
        </el-table-column>
        <el-table-column label="详情" width="72" align="center">
          <template #default="{ row }">
            <el-switch v-model="row.visible_detail" size="small" />
          </template>
        </el-table-column>
        <el-table-column label="类型" width="120">
          <template #default="{ row }">
            <el-select v-model="row.type" size="small">
              <el-option
                v-for="option in typeOptions"
                :key="option.value"
                :label="option.label"
                :value="option.value"
              />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="可搜索" width="82" align="center">
          <template #default="{ row }">
            <el-switch v-model="row.searchable" size="small" />
          </template>
        </el-table-column>
        <el-table-column label="可筛选" width="82" align="center">
          <template #default="{ row }">
            <el-switch v-model="row.filterable" size="small" />
          </template>
        </el-table-column>
        <el-table-column label="筛选方式" width="130">
          <template #default="{ row }">
            <el-select
              v-model="row.filter_type"
              size="small"
              clearable
              :disabled="!row.filterable"
              placeholder="文本"
            >
              <el-option
                v-for="option in filterTypeOptions"
                :key="option.value"
                :label="option.label"
                :value="option.value"
              />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="可排序" width="82" align="center">
          <template #default="{ row }">
            <el-switch v-model="row.sortable" size="small" />
          </template>
        </el-table-column>
        <el-table-column label="可修改" width="82" align="center">
          <template #default="{ row }">
            <el-switch
              v-model="row.editable"
              size="small"
              :disabled="row.column === form.key_column"
            />
          </template>
        </el-table-column>
        <el-table-column label="宽度" width="100">
          <template #default="{ row }">
            <el-input-number
              v-model="row.width"
              size="small"
              :min="40"
              :max="800"
              controls-position="right"
              placeholder="自动"
            />
          </template>
        </el-table-column>
        <el-table-column label="顺序" width="88">
          <template #default="{ row }">
            <el-input-number
              v-model="row.order"
              size="small"
              :min="0"
              :max="99999"
              controls-position="right"
            />
          </template>
        </el-table-column>
        <el-table-column label="值映射" width="100" align="center">
          <template #default="{ row }">
            <el-button text type="primary" size="small" @click="openValueMap(row)">
              {{ valueMapCount(row) ? `${valueMapCount(row)} 项` : '设置' }}
            </el-button>
          </template>
        </el-table-column>
        <el-table-column label="移动" width="100" align="center">
          <template #default="{ row }">
            <el-button text size="small" :disabled="isFirst(row)" @click="move(row, -1)">
              上移
            </el-button>
            <el-button text size="small" :disabled="isLast(row)" @click="move(row, 1)">
              下移
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="valueMapVisible" title="值映射" width="620px">
      <div class="muted" style="margin-bottom: 10px">
        用于把字段原值显示成业务文字，例如 0 → 未完成、1 → 已完成。保存非空映射后，数字字段会自动按标签展示。
      </div>
      <div class="page-actions" style="justify-content: flex-start; margin-bottom: 10px">
        <el-button size="small" @click="addValueMapRow">添加一行</el-button>
        <el-button size="small" :loading="valueMapLoading" @click="generateValueMap">
          从数据生成
        </el-button>
      </div>
      <el-table :data="valueMapRows" size="small">
        <el-table-column label="字段值" width="150">
          <template #default="{ row }">
            <el-input v-model="row.value" size="small" placeholder="如 0" />
          </template>
        </el-table-column>
        <el-table-column label="显示文字">
          <template #default="{ row }">
            <el-input v-model="row.label" size="small" placeholder="如 未完成" />
          </template>
        </el-table-column>
        <el-table-column label="颜色" width="130">
          <template #default="{ row }">
            <el-select v-model="row.type" size="small">
              <el-option
                v-for="option in tagTypeOptions"
                :key="option.value"
                :label="option.label"
                :value="option.value"
              />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="70" align="center">
          <template #default="{ $index }">
            <el-button text type="danger" size="small" @click="removeValueMapRow($index)">
              删除
            </el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="还没有值映射" :image-size="50" />
        </template>
      </el-table>
      <template #footer>
        <el-button @click="valueMapVisible = false">取消</el-button>
        <el-button type="primary" @click="saveValueMap">确定</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="previewVisible" title="配置预览（前 5 行）" width="920px" top="5vh">
      <el-table :data="preview?.rows || []" size="small" border>
        <el-table-column
          v-for="column in preview?.columns || []"
          :key="column.column"
          :prop="column.column"
          :label="column.alias"
          :width="column.width || undefined"
          :align="column.align"
          show-overflow-tooltip
        >
          <template #default="{ row }">
            <el-tag
              v-if="previewIsTag(column)"
              :type="previewTagType(column, row[column.column])"
              size="small"
              effect="light"
            >
              {{ previewDisplay(column, row[column.column]) }}
            </el-tag>
            <span v-else>{{ previewDisplay(column, row[column.column]) }}</span>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="没有预览数据" :image-size="60" />
        </template>
      </el-table>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, reactive, ref, watch } from 'vue'

import api, { errorMessage } from '@/api'
import type {
  AdminTaskSourceDetail,
  TaskDataColumnConfig,
  TaskDataColumnType,
  TaskDataMetaColumn,
  TaskDataTagType,
  TaskDbColumn,
  TaskDbStatus,
  TaskDbTable,
  TaskSourcePreviewResult,
} from '@/types'

const props = defineProps<{ flowId: string }>()

const loading = ref(false)
const saving = ref(false)
const previewing = ref(false)
const databasesLoading = ref(false)
const tablesLoading = ref(false)
const valueMapLoading = ref(false)

const dbStatus = ref<TaskDbStatus | null>(null)
const source = ref<AdminTaskSourceDetail['source'] | null>(null)
const databases = ref<string[]>([])
const tables = ref<TaskDbTable[]>([])
const tableColumns = ref<TaskDbColumn[]>([])
const loadedDatabase = ref('')
const loadedTable = ref('')

const form = reactive({
  display_name: '',
  database_name: '',
  table_name: '',
  key_column: '',
  default_order_column: null as string | null,
  default_order_direction: 'desc' as 'asc' | 'desc',
  columns: [] as TaskDataColumnConfig[],
  page_size: 20,
  is_enabled: true,
})

const valueMapVisible = ref(false)
const valueMapColumn = ref<TaskDataColumnConfig | null>(null)
const valueMapRows = ref<Array<{ value: string; label: string; type: TaskDataTagType }>>([])

const previewVisible = ref(false)
const preview = ref<TaskSourcePreviewResult | null>(null)

const typeOptions: Array<{ label: string; value: TaskDataColumnType }> = [
  { label: '文本', value: 'text' },
  { label: '数字', value: 'number' },
  { label: '日期', value: 'date' },
  { label: '日期时间', value: 'datetime' },
  { label: '标签', value: 'tag' },
  { label: '长文本', value: 'long_text' },
  { label: '布尔', value: 'boolean' },
]

const filterTypeOptions = [
  { label: '文本包含', value: 'text' },
  { label: '下拉选择', value: 'select' },
  { label: '日期范围', value: 'date_range' },
  { label: '数字范围', value: 'number_range' },
]

const tagTypeOptions: Array<{ label: string; value: TaskDataTagType }> = [
  { label: '默认', value: 'info' },
  { label: '成功', value: 'success' },
  { label: '警告', value: 'warning' },
  { label: '危险', value: 'danger' },
  { label: '主要', value: 'primary' },
]

const canUseDb = computed(() => Boolean(dbStatus.value?.ok))

const sortedColumns = computed(() =>
  [...form.columns].sort((a, b) => a.order - b.order || a.column.localeCompare(b.column)),
)

function columnComment(column: string): string {
  return tableColumns.value.find((item) => item.name === column)?.comment || ''
}

function valueMapCount(row: TaskDataColumnConfig): number {
  return Object.keys(row.value_map || {}).length
}

function isFirst(row: TaskDataColumnConfig): boolean {
  return sortedColumns.value[0]?.column === row.column
}

function isLast(row: TaskDataColumnConfig): boolean {
  return sortedColumns.value[sortedColumns.value.length - 1]?.column === row.column
}

function inferType(column: TaskDbColumn): TaskDataColumnType {
  const dataType = (column.data_type || '').toLowerCase()
  if ((column.column_type || '').toLowerCase().startsWith('tinyint(1)')) return 'boolean'
  if (
    ['tinyint', 'smallint', 'mediumint', 'int', 'bigint', 'decimal', 'numeric', 'float', 'double', 'real'].includes(
      dataType,
    )
  ) {
    return 'number'
  }
  if (dataType === 'date') return 'date'
  if (dataType === 'datetime' || dataType === 'timestamp') return 'datetime'
  if (['text', 'mediumtext', 'longtext'].includes(dataType)) return 'long_text'
  return 'text'
}

function defaultColumn(column: TaskDbColumn, index: number): TaskDataColumnConfig {
  const type = inferType(column)
  const isKey = column.name === form.key_column
  return {
    column: column.name,
    alias: column.comment || column.name,
    visible_list: true,
    visible_detail: true,
    order: index * 10,
    width: null,
    align: type === 'number' ? 'right' : 'left',
    type,
    value_map: {},
    empty_text: '—',
    searchable: isKey || ['varchar', 'char'].includes((column.data_type || '').toLowerCase()),
    filterable: false,
    filter_type: null,
    sortable: false,
    editable: false,
  }
}

function autoGenerate(): void {
  if (tableColumns.value.length === 0) {
    ElMessage.warning('请先选择数据库和数据表')
    return
  }
  if (!form.key_column) {
    const primary = tableColumns.value.find((item) => item.column_key === 'PRI')
    form.key_column = primary?.name || tableColumns.value[0]?.name || ''
  }
  const existing = new Map(form.columns.map((item) => [item.column, item]))
  form.columns = tableColumns.value.map(
    (column, index) => existing.get(column.name) || defaultColumn(column, index),
  )
  ensureDefaultOrder()
  ElMessage.success('已按表结构生成字段配置，请按需调整别名和显示方式')
}

function ensureDefaultOrder(): void {
  const names = new Set(form.columns.map((item) => item.column))
  if (!form.default_order_column || !names.has(form.default_order_column)) {
    form.default_order_column = names.has('updated_at') ? 'updated_at' : form.key_column || null
  }
}

function mergeColumns(): void {
  const tableNames = new Set(tableColumns.value.map((item) => item.name))
  form.columns = form.columns
    .filter((item) => tableNames.has(item.column))
    .map((item) => ({
      ...item,
      alias: item.alias || columnComment(item.column) || item.column,
    }))
  ensureDefaultOrder()
}

async function loadStatus(): Promise<void> {
  try {
    const { data } = await api.get<TaskDbStatus>('/admin/task-db/status')
    dbStatus.value = data
  } catch (err) {
    dbStatus.value = { ok: false, configured: true, error: errorMessage(err) }
  }
}

async function loadDatabases(): Promise<void> {
  if (!canUseDb.value) return
  databasesLoading.value = true
  try {
    const { data } = await api.get<{ databases: string[] }>('/admin/task-db/databases')
    databases.value = data.databases
  } catch (err) {
    ElMessage.error(errorMessage(err))
  } finally {
    databasesLoading.value = false
  }
}

async function loadTables(database: string): Promise<void> {
  if (!database || !canUseDb.value) return
  tablesLoading.value = true
  try {
    const { data } = await api.get<{ tables: TaskDbTable[] }>('/admin/task-db/tables', {
      params: { database },
    })
    tables.value = data.tables
    loadedDatabase.value = database
  } catch (err) {
    tables.value = []
    ElMessage.error(errorMessage(err))
  } finally {
    tablesLoading.value = false
  }
}

async function loadColumns(table: string, preserve: boolean): Promise<void> {
  if (!form.database_name || !table || !canUseDb.value) return
  try {
    const { data } = await api.get<{ columns: TaskDbColumn[] }>('/admin/task-db/columns', {
      params: { database: form.database_name, table },
    })
    tableColumns.value = data.columns
    loadedTable.value = table
    if (tableColumns.value.length === 0) {
      ElMessage.warning('未读取到字段，请确认数据表是否有字段')
      return
    }
    if (!form.key_column || !tableColumns.value.some((item) => item.name === form.key_column)) {
      const primary = tableColumns.value.find((item) => item.column_key === 'PRI')
      form.key_column = primary?.name || tableColumns.value[0]?.name || ''
    }
    if (preserve && form.columns.length > 0) {
      mergeColumns()
    } else {
      autoGenerate()
    }
  } catch (err) {
    tableColumns.value = []
    ElMessage.error(errorMessage(err))
  }
}

async function loadConfig(): Promise<void> {
  loading.value = true
  try {
    const { data } = await api.get<AdminTaskSourceDetail>(
      `/admin/flows/${props.flowId}/task-source`,
    )
    source.value = data.source
    form.display_name = data.source.display_name || `${data.flow.display_name}数据`
    form.database_name = data.source.database_name || ''
    form.table_name = data.source.table_name || ''
    form.key_column = data.source.key_column || ''
    form.default_order_column = data.source.default_order_column || null
    form.default_order_direction = data.source.default_order_direction || 'desc'
    form.page_size = data.source.page_size || 20
    form.is_enabled = data.source.is_enabled ?? true
    form.columns = (data.source.columns || []).map((item) => ({
      ...item,
      type:
        item.type === 'number' && Object.keys(item.value_map || {}).length > 0
          ? 'tag'
          : item.type,
      editable: Boolean(item.editable),
      width: item.width ?? null,
    }))

    await loadStatus()
    await loadDatabases()
    if (form.database_name) {
      await loadTables(form.database_name)
    }
    if (form.database_name && form.table_name) {
      await loadColumns(form.table_name, true)
    }
  } catch (err) {
    ElMessage.error(errorMessage(err))
  } finally {
    loading.value = false
  }
}

async function onDatabaseChange(): Promise<void> {
  if (
    form.database_name &&
    form.database_name === loadedDatabase.value &&
    form.table_name &&
    form.columns.length > 0
  ) {
    await loadTables(form.database_name)
    return
  }
  form.table_name = ''
  form.key_column = ''
  form.default_order_column = null
  form.columns = []
  tables.value = []
  tableColumns.value = []
  loadedTable.value = ''
  await loadTables(form.database_name)
}

async function onTableChange(): Promise<void> {
  if (
    form.table_name &&
    form.table_name === loadedTable.value &&
    form.columns.length > 0
  ) {
    await loadColumns(form.table_name, true)
    return
  }
  form.key_column = ''
  form.default_order_column = null
  form.columns = []
  tableColumns.value = []
  await loadColumns(form.table_name, false)
}

function move(row: TaskDataColumnConfig, delta: number): void {
  const items = sortedColumns.value
  const index = items.findIndex((item) => item.column === row.column)
  const target = index + delta
  if (index < 0 || target < 0 || target >= items.length) return
  const list = [...items]
  ;[list[index], list[target]] = [list[target], list[index]]
  list.forEach((item, order) => {
    item.order = order * 10
  })
}

function openValueMap(row: TaskDataColumnConfig): void {
  valueMapColumn.value = row
  valueMapRows.value = Object.entries(row.value_map || {}).map(([value, item]) => ({
    value,
    label: item.label,
    type: item.type || 'info',
  }))
  valueMapVisible.value = true
}

function addValueMapRow(): void {
  valueMapRows.value.push({ value: '', label: '', type: 'info' })
}

function removeValueMapRow(index: number): void {
  valueMapRows.value.splice(index, 1)
}

async function generateValueMap(): Promise<void> {
  const column = valueMapColumn.value
  if (!column || !form.database_name || !form.table_name) return
  valueMapLoading.value = true
  try {
    const { data } = await api.get<{ values: unknown[] }>('/admin/task-db/values', {
      params: {
        database: form.database_name,
        table: form.table_name,
        column: column.column,
        limit: 50,
      },
    })
    valueMapRows.value = data.values.map((value) => ({
      value: String(value ?? ''),
      label: String(value ?? ''),
      type: 'info' as TaskDataTagType,
    }))
    if (valueMapRows.value.length === 0) {
      ElMessage.info('该字段没有可用的值')
    }
  } catch (err) {
    ElMessage.error(errorMessage(err))
  } finally {
    valueMapLoading.value = false
  }
}

function saveValueMap(): void {
  if (!valueMapColumn.value) return
  const result: Record<string, { label: string; type: TaskDataTagType }> = {}
  for (const row of valueMapRows.value) {
    const value = row.value.trim()
    const label = row.label.trim()
    if (!value || !label) continue
    result[value] = { label, type: row.type || 'info' }
  }
  valueMapColumn.value.value_map = result
  if (Object.keys(result).length > 0 && valueMapColumn.value.type === 'number') {
    valueMapColumn.value.type = 'tag'
  }
  valueMapVisible.value = false
}

function buildPayload() {
  const names = new Set(form.columns.map((item) => item.column))
  const defaultOrder = form.default_order_column && names.has(form.default_order_column)
    ? form.default_order_column
    : form.key_column
  return {
    display_name: form.display_name.trim() || form.table_name,
    database_name: form.database_name,
    table_name: form.table_name,
    key_column: form.key_column,
    default_order_column: defaultOrder,
    default_order_direction: form.default_order_direction,
    columns: sortedColumns.value.map((item) => ({
      ...item,
      alias: item.alias.trim() || item.column,
      width: item.width ?? null,
      editable: item.column === form.key_column ? false : item.editable,
    })),
    page_size: form.page_size,
    is_enabled: form.is_enabled,
  }
}

function validateForm(): string {
  if (!form.database_name) return '请选择数据库'
  if (!form.table_name) return '请选择数据表'
  if (!form.key_column) return '请选择主键字段'
  if (!form.columns.some((item) => item.visible_list)) return '请至少选择一个列表显示字段'
  if (!form.columns.some((item) => item.visible_detail)) return '请至少选择一个详情显示字段'
  if (form.columns.some((item) => !item.alias.trim())) return '字段别名不能为空'
  return ''
}

async function saveConfig(): Promise<void> {
  const message = validateForm()
  if (message) {
    ElMessage.warning(message)
    return
  }
  saving.value = true
  try {
    const { data } = await api.put<{ source: AdminTaskSourceDetail['source'] }>(
      `/admin/flows/${props.flowId}/task-source`,
      buildPayload(),
    )
    source.value = data.source
    ElMessage.success('执行数据配置已保存')
  } catch (err) {
    ElMessage.error(errorMessage(err))
  } finally {
    saving.value = false
  }
}

async function previewConfig(): Promise<void> {
  const message = validateForm()
  if (message) {
    ElMessage.warning(message)
    return
  }
  previewing.value = true
  try {
    const { data } = await api.post<TaskSourcePreviewResult>(
      `/admin/flows/${props.flowId}/task-source/preview`,
      { ...buildPayload(), limit: 5 },
    )
    preview.value = data
    previewVisible.value = true
  } catch (err) {
    ElMessage.error(errorMessage(err))
  } finally {
    previewing.value = false
  }
}

async function removeConfig(): Promise<void> {
  try {
    await ElMessageBox.confirm(
      '确定要删除该流程的执行数据配置吗？业务端将不再显示该流程的数据。',
      '删除执行数据配置',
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
    await api.delete(`/admin/flows/${props.flowId}/task-source`)
    source.value = { configured: false }
    form.columns = []
    ElMessage.success('配置已删除')
  } catch (err) {
    ElMessage.error(errorMessage(err))
  }
}

function previewIsTag(
  column: Pick<TaskDataMetaColumn, 'type' | 'value_map'>,
): boolean {
  return (
    column.type === 'tag' ||
    (column.type === 'number' && Object.keys(column.value_map || {}).length > 0)
  )
}

function previewDisplay(
  column: Pick<TaskDataMetaColumn, 'column' | 'alias' | 'type' | 'value_map' | 'empty_text'>,
  value: unknown,
): string {
  if (value === null || value === undefined || value === '') {
    return column.empty_text || '—'
  }
  const mapped = column.value_map?.[String(value)]
  if (mapped?.label) return mapped.label
  if (column.type === 'boolean') return value ? '是' : '否'
  return String(value)
}

function previewTagType(
  column: Pick<TaskDataMetaColumn, 'value_map'>,
  value: unknown,
): TaskDataTagType {
  return column.value_map?.[String(value ?? '')]?.type || 'info'
}

watch(
  () => props.flowId,
  () => {
    if (props.flowId) loadConfig()
  },
)

onMounted(loadConfig)
</script>
