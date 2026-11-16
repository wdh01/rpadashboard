<template>
  <div>
    <div class="page-head">
      <div>
        <h2>账号管理</h2>
        <p>每个部门一个账号，账号只能看到分配给它的流程；执行者名单按部门维护。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadAll">刷新</el-button>
        <el-button type="primary" @click="openCreate">
          <el-icon style="margin-right: 6px"><Plus /></el-icon>
          新建账号
        </el-button>
      </div>
    </div>

    <div class="filter-bar">
      <el-input v-model="keyword" placeholder="搜索用户名或显示名称" clearable />
      <el-select v-model="departmentFilter" placeholder="全部部门" clearable>
        <el-option
          v-for="department in departments"
          :key="department.id"
          :label="department.name"
          :value="department.id"
        />
      </el-select>
      <span class="muted">共 {{ filteredUsers.length }} 个账号</span>
    </div>

    <el-card class="panel" shadow="never">
      <el-table v-loading="loading" :data="filteredUsers" row-key="id" stripe>
        <el-table-column prop="username" label="用户名" width="130" />
        <el-table-column prop="display_name" label="显示名称" min-width="160" />
        <el-table-column prop="department_name" label="部门" width="150" />
        <el-table-column label="可见流程" width="100" align="center">
          <template #default="{ row }">
            <el-tag type="info" effect="plain" size="small">{{ row.flow_ids.length }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90" align="center">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'info'" size="small" effect="plain">
              {{ row.is_active ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="最后登录" width="170">
          <template #default="{ row }">{{ formatDateTime(row.last_login_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="290" fixed="right">
          <template #default="{ row }">
            <div class="table-actions">
              <el-button text type="primary" size="small" @click="openEdit(row)">
                编辑
              </el-button>
              <el-button text type="primary" size="small" @click="openAssign(row)">
                分配流程
              </el-button>
              <el-button text type="warning" size="small" @click="openReset(row)">
                重置密码
              </el-button>
              <el-button
                v-if="row.is_active"
                text
                type="danger"
                size="small"
                @click="disableUser(row)"
              >
                停用
              </el-button>
              <el-button
                v-else
                text
                type="success"
                size="small"
                @click="enableUser(row)"
              >
                启用
              </el-button>
            </div>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="还没有部门账号" />
        </template>
      </el-table>
    </el-card>

    <!-- 新建账号 -->
    <el-dialog v-model="createVisible" title="新建部门账号" width="620px" destroy-on-close>
      <el-form ref="createFormRef" :model="createForm" :rules="createRules" label-width="100px">
        <el-form-item label="用户名" prop="username">
          <el-input v-model="createForm.username" placeholder="例如：wuliu" maxlength="64" />
        </el-form-item>
        <el-form-item label="显示名称" prop="display_name">
          <el-input v-model="createForm.display_name" placeholder="例如：物流部" maxlength="100" />
        </el-form-item>
        <el-form-item label="部门" prop="department_id">
          <el-select v-model="createForm.department_id" placeholder="请选择部门" style="width: 100%">
            <el-option
              v-for="department in activeDepartments"
              :key="department.id"
              :label="department.name"
              :value="department.id"
            />
          </el-select>
          <div v-if="activeDepartments.length === 0" class="form-tip">
            还没有部门，请先到「部门管理」创建。
          </div>
        </el-form-item>
        <el-form-item label="初始密码" prop="password">
          <div style="display: flex; gap: 8px; width: 100%">
            <el-input v-model="createForm.password" placeholder="至少 8 位" style="flex: 1" />
            <el-button @click="generatePassword">随机生成</el-button>
          </div>
          <div class="form-tip">首次登录会强制修改密码。</div>
        </el-form-item>
        <el-form-item label="可见流程">
          <div class="checkbox-panel" style="width: 100%; max-height: 220px">
            <el-checkbox-group v-model="createForm.flow_ids">
              <el-checkbox
                v-for="flow in flows"
                :key="flow.id"
                :value="flow.id"
                style="display: block; margin-bottom: 6px"
              >
                {{ flow.display_name }}
                <span class="muted">（{{ flow.deployment_name }}）</span>
              </el-checkbox>
            </el-checkbox-group>
            <el-empty v-if="flows.length === 0" description="还没有流程" :image-size="50" />
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="createUser">创建</el-button>
      </template>
    </el-dialog>

    <!-- 编辑账号 -->
    <el-dialog v-model="editVisible" title="编辑账号" width="520px" destroy-on-close>
      <el-form :model="editForm" label-width="100px">
        <el-form-item label="用户名">
          <el-input :model-value="editingUser?.username" disabled />
        </el-form-item>
        <el-form-item label="显示名称">
          <el-input v-model="editForm.display_name" maxlength="100" />
        </el-form-item>
        <el-form-item label="部门">
          <el-select v-model="editForm.department_id" style="width: 100%">
            <el-option
              v-for="department in activeDepartments"
              :key="department.id"
              :label="department.name"
              :value="department.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-switch v-model="editForm.is_active" active-text="启用" inactive-text="停用" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" :loading="editing" @click="saveEdit">保存</el-button>
      </template>
    </el-dialog>

    <!-- 分配流程 -->
    <el-drawer v-model="assignVisible" title="分配可见流程" size="460px" destroy-on-close>
      <div class="muted" style="margin-bottom: 14px">
        账号：{{ assigningUser?.display_name }}（{{ assigningUser?.username }}）
      </div>
      <el-checkbox-group v-model="assignForm.flow_ids">
        <el-checkbox
          v-for="flow in flows"
          :key="flow.id"
          :value="flow.id"
          style="display: flex; margin-bottom: 12px; height: auto"
        >
          <div>
            <div>{{ flow.display_name }}</div>
            <div class="mono muted">{{ flow.deployment_name }}</div>
          </div>
        </el-checkbox>
      </el-checkbox-group>
      <el-empty v-if="flows.length === 0" description="还没有流程" :image-size="70" />
      <template #footer>
        <el-button @click="assignVisible = false">取消</el-button>
        <el-button type="primary" :loading="assigning" @click="saveAssign">保存</el-button>
      </template>
    </el-drawer>

    <!-- 重置密码 -->
    <el-dialog v-model="resetVisible" title="重置密码" width="460px" destroy-on-close>
      <div class="muted" style="margin-bottom: 14px">
        账号：{{ resettingUser?.display_name }}（{{ resettingUser?.username }}）
      </div>
      <el-form label-width="90px">
        <el-form-item label="新密码">
          <div style="display: flex; gap: 8px; width: 100%">
            <el-input v-model="resetPassword" placeholder="至少 8 位" style="flex: 1" />
            <el-button @click="generatePassword(true)">随机生成</el-button>
          </div>
          <div class="form-tip">重置后该账号会被强制下线，下次登录必须修改密码。</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="resetVisible = false">取消</el-button>
        <el-button type="primary" :loading="resetting" @click="saveReset">重置</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { Plus } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'
import { computed, onMounted, reactive, ref } from 'vue'

import api, { errorMessage } from '@/api'
import type { AdminFlow, AdminUser, Department } from '@/types'
import { formatDateTime } from '@/utils'

const users = ref<AdminUser[]>([])
const departments = ref<Department[]>([])
const flows = ref<AdminFlow[]>([])
const loading = ref(false)
const keyword = ref('')
const departmentFilter = ref<number | null>(null)

const createVisible = ref(false)
const creating = ref(false)
const createFormRef = ref<FormInstance>()
const createForm = reactive({
  username: '',
  display_name: '',
  department_id: null as number | null,
  password: '',
  flow_ids: [] as string[],
})

const editVisible = ref(false)
const editing = ref(false)
const editingUser = ref<AdminUser | null>(null)
const editForm = reactive({
  display_name: '',
  department_id: null as number | null,
  is_active: true,
})

const assignVisible = ref(false)
const assigning = ref(false)
const assigningUser = ref<AdminUser | null>(null)
const assignForm = reactive({ flow_ids: [] as string[] })

const resetVisible = ref(false)
const resetting = ref(false)
const resettingUser = ref<AdminUser | null>(null)
const resetPassword = ref('')

const activeDepartments = computed(() => departments.value.filter((item) => item.is_active))

const filteredUsers = computed(() => {
  const text = keyword.value.trim().toLowerCase()
  return users.value.filter((item) => {
    if (departmentFilter.value !== null && item.department_id !== departmentFilter.value) {
      return false
    }
    if (!text) return true
    return (
      item.username.toLowerCase().includes(text) ||
      item.display_name.toLowerCase().includes(text)
    )
  })
})

const createRules: FormRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    {
      pattern: /^[A-Za-z0-9_.-]{2,64}$/,
      message: '只能包含字母、数字、下划线、点和短横线',
      trigger: 'blur',
    },
  ],
  display_name: [{ required: true, message: '请输入显示名称', trigger: 'blur' }],
  department_id: [{ required: true, message: '请选择部门', trigger: 'change' }],
  password: [
    { required: true, message: '请输入初始密码', trigger: 'blur' },
    { min: 8, message: '密码至少 8 位', trigger: 'blur' },
  ],
}

async function loadAll(): Promise<void> {
  loading.value = true
  try {
    const [userResponse, departmentResponse, flowResponse] = await Promise.all([
      api.get<{ users: AdminUser[] }>('/admin/users'),
      api.get<{ departments: Department[] }>('/admin/departments'),
      api.get<{ flows: AdminFlow[] }>('/admin/flows'),
    ])
    users.value = userResponse.data.users
    departments.value = departmentResponse.data.departments
    flows.value = flowResponse.data.flows
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  createVisible.value = true
  createForm.username = ''
  createForm.display_name = ''
  createForm.department_id = activeDepartments.value[0]?.id ?? null
  createForm.password = ''
  createForm.flow_ids = []
}

function generatePassword(forReset = false): void {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$'
  let value = ''
  for (let index = 0; index < 12; index += 1) {
    value += chars[Math.floor(Math.random() * chars.length)]
  }
  if (forReset) {
    resetPassword.value = value
  } else {
    createForm.password = value
  }
  ElMessage.info(`已生成密码：${value}，请复制后发给使用人`)
}

async function createUser(): Promise<void> {
  const valid = await createFormRef.value?.validate().catch(() => false)
  if (!valid) return
  creating.value = true
  try {
    await api.post('/admin/users', {
      username: createForm.username.trim(),
      display_name: createForm.display_name.trim(),
      department_id: createForm.department_id,
      password: createForm.password,
      flow_ids: createForm.flow_ids,
    })
    ElMessage.success('账号已创建')
    createVisible.value = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    creating.value = false
  }
}

function openEdit(user: AdminUser): void {
  editingUser.value = user
  editForm.display_name = user.display_name
  editForm.department_id = user.department_id
  editForm.is_active = user.is_active
  editVisible.value = true
}

async function saveEdit(): Promise<void> {
  if (!editingUser.value) return
  if (!editForm.display_name.trim()) {
    ElMessage.warning('请填写显示名称')
    return
  }
  editing.value = true
  try {
    await api.patch(`/admin/users/${editingUser.value.id}`, {
      display_name: editForm.display_name.trim(),
      department_id: editForm.department_id,
      is_active: editForm.is_active,
    })
    ElMessage.success('账号已更新')
    editVisible.value = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    editing.value = false
  }
}

function openAssign(user: AdminUser): void {
  assigningUser.value = user
  assignForm.flow_ids = [...user.flow_ids]
  assignVisible.value = true
}

async function saveAssign(): Promise<void> {
  if (!assigningUser.value) return
  assigning.value = true
  try {
    await api.put(`/admin/users/${assigningUser.value.id}/flows`, {
      flow_ids: assignForm.flow_ids,
    })
    ElMessage.success('流程权限已保存')
    assignVisible.value = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    assigning.value = false
  }
}

function openReset(user: AdminUser): void {
  resettingUser.value = user
  resetPassword.value = ''
  resetVisible.value = true
}

async function saveReset(): Promise<void> {
  if (!resettingUser.value) return
  if (resetPassword.value.length < 8) {
    ElMessage.warning('密码至少 8 位')
    return
  }
  resetting.value = true
  try {
    await api.post(`/admin/users/${resettingUser.value.id}/reset-password`, {
      password: resetPassword.value,
    })
    ElMessage.success('密码已重置，请把新密码发给使用人')
    resetVisible.value = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    resetting.value = false
  }
}

async function disableUser(user: AdminUser): Promise<void> {
  try {
    await ElMessageBox.confirm(`确定要停用账号「${user.display_name}」吗？`, '停用账号', {
      type: 'warning',
      confirmButtonText: '停用',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await api.delete(`/admin/users/${user.id}`)
    ElMessage.success('账号已停用')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}

async function enableUser(user: AdminUser): Promise<void> {
  try {
    await api.patch(`/admin/users/${user.id}`, { is_active: true })
    ElMessage.success('账号已启用')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}

onMounted(loadAll)
</script>
