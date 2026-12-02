<template>
  <div>
    <div class="page-head">
      <div>
        <h2>执行者管理</h2>
        <p>执行者按部门维护，业务端只能选择本部门启用的执行者；业务用户ID 用于自动化任务通知。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadAll">刷新</el-button>
        <el-button type="primary" :disabled="departments.length === 0" @click="openCreate">
          <el-icon style="margin-right: 6px"><Plus /></el-icon>
          新增执行者
        </el-button>
      </div>
    </div>

    <div class="filter-bar">
      <el-select v-model="departmentFilter" placeholder="全部部门" clearable>
        <el-option
          v-for="department in departments"
          :key="department.id"
          :label="department.name"
          :value="department.id"
        />
      </el-select>
      <span class="muted">共 {{ filteredExecutors.length }} 人</span>
    </div>

    <el-card class="panel" shadow="never">
      <el-table v-loading="loading" :data="filteredExecutors" row-key="id" stripe>
        <el-table-column prop="department_name" label="部门" width="180" />
        <el-table-column prop="name" label="姓名" min-width="160" />
        <el-table-column label="业务用户ID" width="180">
          <template #default="{ row }">
            <span v-if="row.business_user_id" class="mono">{{ row.business_user_id }}</span>
            <el-tag v-else type="warning" size="small" effect="plain">未配置</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="sort_order" label="排序" width="90" align="center" />
        <el-table-column label="状态" width="100" align="center">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'info'" size="small" effect="plain">
              {{ row.is_active ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" width="180">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="190" fixed="right">
          <template #default="{ row }">
            <div class="table-actions">
              <el-button text type="primary" size="small" @click="openEdit(row)">
                编辑
              </el-button>
              <el-button
                v-if="row.is_active"
                text
                type="warning"
                size="small"
                @click="toggleActive(row, false)"
              >
                停用
              </el-button>
              <el-button
                v-else
                text
                type="success"
                size="small"
                @click="toggleActive(row, true)"
              >
                启用
              </el-button>
              <el-button text type="danger" size="small" @click="removeExecutor(row)">
                删除
              </el-button>
            </div>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="还没有执行者" />
        </template>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑执行者' : '新增执行者'" width="480px" destroy-on-close>
      <el-form label-width="90px">
        <el-form-item label="部门" required>
          <el-select v-model="form.department_id" style="width: 100%">
            <el-option
              v-for="department in activeDepartments"
              :key="department.id"
              :label="department.name"
              :value="department.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="姓名" required>
          <el-input v-model="form.name" maxlength="100" placeholder="例如：张三" />
        </el-form-item>
        <el-form-item label="业务用户ID">
          <el-input
            v-model="form.business_user_id"
            maxlength="64"
            placeholder="例如：1adg6f78（飞书/企微 user_id）"
          />
          <div class="form-tip">用于自动化任务结果通知；留空则该执行者不能运行需要用户ID的流程。</div>
          <div v-if="businessUserIdTaken" class="form-tip" style="color: #e6a23c">
            该 ID 已被其他执行者使用，请确认是否重复。
          </div>
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="form.sort_order" :min="0" :max="9999" />
          <span class="form-tip" style="margin-left: 12px">数字越小越靠前</span>
        </el-form-item>
        <el-form-item label="状态">
          <el-switch v-model="form.is_active" active-text="启用" inactive-text="停用" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { Plus } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, reactive, ref } from 'vue'

import api, { errorMessage } from '@/api'
import type { AdminExecutor, Department } from '@/types'
import { formatDateTime } from '@/utils'

const executors = ref<AdminExecutor[]>([])
const departments = ref<Department[]>([])
const loading = ref(false)
const departmentFilter = ref<number | null>(null)

const dialogVisible = ref(false)
const saving = ref(false)
const editingId = ref<number | null>(null)
const form = reactive({
  department_id: null as number | null,
  name: '',
  business_user_id: '',
  sort_order: 0,
  is_active: true,
})

const activeDepartments = computed(() => departments.value.filter((item) => item.is_active))

const businessUserIdTaken = computed(() => {
  const value = form.business_user_id.trim()
  if (!value) return false
  return executors.value.some(
    (item) => item.id !== editingId.value && item.business_user_id === value,
  )
})

const filteredExecutors = computed(() => {
  if (departmentFilter.value === null) return executors.value
  return executors.value.filter((item) => item.department_id === departmentFilter.value)
})

async function loadAll(): Promise<void> {
  loading.value = true
  try {
    const [executorResponse, departmentResponse] = await Promise.all([
      api.get<{ executors: AdminExecutor[] }>('/admin/executors'),
      api.get<{ departments: Department[] }>('/admin/departments'),
    ])
    executors.value = executorResponse.data.executors
    departments.value = departmentResponse.data.departments
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  editingId.value = null
  form.department_id = activeDepartments.value[0]?.id ?? null
  form.name = ''
  form.business_user_id = ''
  form.sort_order = 0
  form.is_active = true
  dialogVisible.value = true
}

function openEdit(row: AdminExecutor): void {
  editingId.value = row.id
  form.department_id = row.department_id
  form.name = row.name
  form.business_user_id = row.business_user_id || ''
  form.sort_order = row.sort_order
  form.is_active = row.is_active
  dialogVisible.value = true
}

async function save(): Promise<void> {
  if (!form.department_id) {
    ElMessage.warning('请选择部门')
    return
  }
  if (!form.name.trim()) {
    ElMessage.warning('请填写姓名')
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      await api.patch(`/admin/executors/${editingId.value}`, {
        department_id: form.department_id,
        name: form.name.trim(),
        business_user_id: form.business_user_id.trim(),
        sort_order: form.sort_order,
        is_active: form.is_active,
      })
    } else {
      await api.post('/admin/executors', {
        department_id: form.department_id,
        name: form.name.trim(),
        business_user_id: form.business_user_id.trim(),
        sort_order: form.sort_order,
      })
    }
    ElMessage.success('执行者已保存')
    dialogVisible.value = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    saving.value = false
  }
}

async function toggleActive(row: AdminExecutor, value: boolean): Promise<void> {
  try {
    await api.patch(`/admin/executors/${row.id}`, { is_active: value })
    ElMessage.success(value ? '已启用' : '已停用')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}

async function removeExecutor(row: AdminExecutor): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定要删除执行者「${row.name}」吗？如果已有运行记录，将改为停用。`,
      '删除执行者',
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
    await api.delete(`/admin/executors/${row.id}`)
    ElMessage.success('执行者已删除')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}

onMounted(loadAll)
</script>
