<template>
  <div>
    <div class="page-head">
      <div>
        <h2>部门管理</h2>
        <p>部门用于归属账号和执行者。建议一个部门一个账号。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="load">刷新</el-button>
        <el-button type="primary" @click="openCreate">
          <el-icon style="margin-right: 6px"><Plus /></el-icon>
          新增部门
        </el-button>
      </div>
    </div>

    <el-card class="panel" shadow="never">
      <el-table v-loading="loading" :data="departments" row-key="id" stripe>
        <el-table-column prop="name" label="部门名称" min-width="200" />
        <el-table-column prop="user_count" label="账号数" width="100" align="center" />
        <el-table-column prop="executor_count" label="执行者数" width="110" align="center" />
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
        <el-table-column label="操作" width="200" fixed="right">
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
              <el-button text type="danger" size="small" @click="remove(row)">
                删除
              </el-button>
            </div>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="还没有部门，请先创建部门再创建账号" />
        </template>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑部门' : '新增部门'" width="440px" destroy-on-close>
      <el-form label-width="80px">
        <el-form-item label="部门名称" required>
          <el-input v-model="form.name" maxlength="100" placeholder="例如：物流部" />
        </el-form-item>
        <el-form-item v-if="editingId" label="状态">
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
import { onMounted, reactive, ref } from 'vue'

import api, { errorMessage } from '@/api'
import type { Department } from '@/types'
import { formatDateTime } from '@/utils'

const departments = ref<Department[]>([])
const loading = ref(false)
const dialogVisible = ref(false)
const saving = ref(false)
const editingId = ref<number | null>(null)
const form = reactive({ name: '', is_active: true })

async function load(): Promise<void> {
  loading.value = true
  try {
    const { data } = await api.get<{ departments: Department[] }>('/admin/departments')
    departments.value = data.departments
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  editingId.value = null
  form.name = ''
  form.is_active = true
  dialogVisible.value = true
}

function openEdit(row: Department): void {
  editingId.value = row.id
  form.name = row.name
  form.is_active = row.is_active
  dialogVisible.value = true
}

async function save(): Promise<void> {
  if (!form.name.trim()) {
    ElMessage.warning('请填写部门名称')
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      await api.patch(`/admin/departments/${editingId.value}`, {
        name: form.name.trim(),
        is_active: form.is_active,
      })
    } else {
      await api.post('/admin/departments', { name: form.name.trim() })
    }
    ElMessage.success('部门已保存')
    dialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    saving.value = false
  }
}

async function toggleActive(row: Department, value: boolean): Promise<void> {
  try {
    await api.patch(`/admin/departments/${row.id}`, { is_active: value })
    ElMessage.success(value ? '已启用' : '已停用')
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}

async function remove(row: Department): Promise<void> {
  try {
    await ElMessageBox.confirm(`确定要删除部门「${row.name}」吗？`, '删除部门', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await api.delete(`/admin/departments/${row.id}`)
    ElMessage.success('部门已删除')
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}

onMounted(load)
</script>
