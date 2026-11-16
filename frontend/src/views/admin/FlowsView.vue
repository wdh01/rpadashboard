<template>
  <div>
    <div class="page-head">
      <div>
        <h2>流程管理</h2>
        <p>从 Prefect 同步部署，配置门户显示名称、启用状态和部门可见范围。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadFlows">刷新</el-button>
        <el-button type="primary" @click="openAddDialog">
          <el-icon style="margin-right: 6px"><Plus /></el-icon>
          添加流程
        </el-button>
      </div>
    </div>

    <el-card class="panel" shadow="never">
      <el-table v-loading="loading" :data="flows" row-key="id" stripe>
        <el-table-column label="显示名称" min-width="190">
          <template #default="{ row }">
            <el-link type="primary" :underline="false" @click="openDetail(row.id)">
              {{ row.display_name }}
            </el-link>
            <div v-if="row.description" class="muted" style="margin-top: 3px">
              {{ row.description }}
            </div>
          </template>
        </el-table-column>
        <el-table-column label="Prefect 流程 / 部署" min-width="210">
          <template #default="{ row }">
            <div>{{ row.prefect_flow_name || '—' }}</div>
            <div class="mono muted">{{ row.deployment_name }}</div>
          </template>
        </el-table-column>
        <el-table-column prop="work_pool_name" label="工作池" width="130" />
        <el-table-column label="部署状态" width="110">
          <template #default="{ row }">
            <StatusTag :status="row.deployment_status" kind="deployment" />
          </template>
        </el-table-column>
        <el-table-column label="可见账号" width="95" align="center">
          <template #default="{ row }">{{ row.permission_count }}</template>
        </el-table-column>
        <el-table-column prop="sort_order" label="排序" width="75" align="center" />
        <el-table-column label="启用" width="90" align="center">
          <template #default="{ row }">
            <el-switch
              :model-value="row.is_enabled"
              :loading="row.__switching"
              @change="(value: boolean) => toggleEnabled(row, value)"
            />
          </template>
        </el-table-column>
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">{{ formatDateTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="160" fixed="right">
          <template #default="{ row }">
            <div class="table-actions">
              <el-button text type="primary" size="small" @click="openDetail(row.id)">
                编辑
              </el-button>
              <el-button text type="danger" size="small" @click="removeFlow(row)">
                删除
              </el-button>
            </div>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="还没有添加流程，点击右上角「添加流程」从 Prefect 选择部署" />
        </template>
      </el-table>
    </el-card>

    <el-dialog
      v-model="dialogVisible"
      title="从 Prefect 添加流程"
      width="920px"
      top="6vh"
      destroy-on-close
    >
      <div class="filter-bar" style="box-shadow: none; margin-bottom: 12px">
        <el-input v-model="search" placeholder="搜索流程或部署名称" clearable style="width: 260px" />
        <el-button :loading="deploymentsLoading" @click="loadDeployments">重新同步</el-button>
        <span class="muted">选择要开放给业务人员的 Prefect 部署</span>
      </div>

      <el-table
        v-loading="deploymentsLoading"
        :data="filteredDeployments"
        height="330"
        highlight-current-row
        @row-click="selectDeployment"
      >
        <el-table-column width="48">
          <template #default="{ row }">
            <el-radio
              v-model="selectedDeploymentId"
              :value="row.id"
              :disabled="row.added"
              @click.stop
            >
              <span />
            </el-radio>
          </template>
        </el-table-column>
        <el-table-column label="流程" min-width="150">
          <template #default="{ row }">{{ row.flow_name || '—' }}</template>
        </el-table-column>
        <el-table-column prop="name" label="部署名称" min-width="170" />
        <el-table-column prop="work_pool_name" label="工作池" width="130" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <StatusTag :status="row.paused ? 'PAUSED' : row.status" kind="deployment" />
          </template>
        </el-table-column>
        <el-table-column label="门户" width="100">
          <template #default="{ row }">
            <el-tag v-if="row.added" type="info" size="small" effect="plain">
              已添加
            </el-tag>
            <span v-else class="muted">未添加</span>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="没有找到 Prefect 部署" :image-size="80" />
        </template>
      </el-table>

      <el-divider />

      <el-form label-width="100px" style="max-width: 640px">
        <el-form-item label="显示名称" required>
          <el-input v-model="addForm.display_name" placeholder="业务人员看到的流程名称" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input
            v-model="addForm.description"
            type="textarea"
            :rows="2"
            placeholder="选填，显示在流程列表中的简短说明"
          />
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="addForm.sort_order" :min="0" :max="9999" />
          <span class="form-tip" style="margin-left: 12px">数字越小越靠前</span>
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="addForm.is_enabled" />
          <span class="form-tip" style="margin-left: 12px">停用后业务端不可见</span>
        </el-form-item>
        <el-form-item label="允许并发">
          <el-switch v-model="addForm.allow_concurrent" />
          <span class="form-tip" style="margin-left: 12px">
            默认同一流程只允许一个运行实例
          </span>
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="adding" @click="addFlow">添加</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { Plus } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import api, { errorMessage } from '@/api'
import StatusTag from '@/components/StatusTag.vue'
import type { AdminFlow, Deployment } from '@/types'
import { formatDateTime } from '@/utils'

const router = useRouter()

const flows = ref<Array<AdminFlow & { __switching?: boolean }>>([])
const loading = ref(false)

const dialogVisible = ref(false)
const deployments = ref<Deployment[]>([])
const deploymentsLoading = ref(false)
const selectedDeploymentId = ref('')
const search = ref('')
const adding = ref(false)

const addForm = reactive({
  display_name: '',
  description: '',
  sort_order: 0,
  is_enabled: true,
  allow_concurrent: false,
})

const filteredDeployments = computed(() => {
  const keyword = search.value.trim().toLowerCase()
  if (!keyword) return deployments.value
  return deployments.value.filter(
    (item) =>
      item.flow_name.toLowerCase().includes(keyword) ||
      item.name.toLowerCase().includes(keyword),
  )
})

async function loadFlows(): Promise<void> {
  loading.value = true
  try {
    const { data } = await api.get<{ flows: AdminFlow[] }>('/admin/flows')
    flows.value = data.flows
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    loading.value = false
  }
}

async function loadDeployments(): Promise<void> {
  deploymentsLoading.value = true
  try {
    const { data } = await api.get<{ deployments: Deployment[] }>('/admin/deployments')
    deployments.value = data.deployments
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    deploymentsLoading.value = false
  }
}

function openAddDialog(): void {
  dialogVisible.value = true
  search.value = ''
  selectedDeploymentId.value = ''
  addForm.display_name = ''
  addForm.description = ''
  addForm.sort_order = 0
  addForm.is_enabled = true
  addForm.allow_concurrent = false
  loadDeployments()
}

function selectDeployment(row: Deployment): void {
  if (row.added) return
  selectedDeploymentId.value = row.id
  if (!addForm.display_name) {
    addForm.display_name =
      row.flow_name && row.flow_name !== row.name
        ? `${row.flow_name}（${row.name}）`
        : row.name
  }
}

async function addFlow(): Promise<void> {
  if (!selectedDeploymentId.value) {
    ElMessage.warning('请先选择一个 Prefect 部署')
    return
  }
  if (!addForm.display_name.trim()) {
    ElMessage.warning('请填写显示名称')
    return
  }
  adding.value = true
  try {
    const { data } = await api.post<{ flow: AdminFlow }>('/admin/flows', {
      deployment_id: selectedDeploymentId.value,
      display_name: addForm.display_name.trim(),
      description: addForm.description,
      sort_order: addForm.sort_order,
      is_enabled: addForm.is_enabled,
      allow_concurrent: addForm.allow_concurrent,
    })
    ElMessage.success('流程已添加')
    dialogVisible.value = false
    await loadFlows()
    router.push(`/admin/flows/${data.flow.id}`)
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    adding.value = false
  }
}

async function toggleEnabled(row: AdminFlow & { __switching?: boolean }, value: boolean): Promise<void> {
  row.__switching = true
  try {
    await api.patch(`/admin/flows/${row.id}`, { is_enabled: value })
    row.is_enabled = value
    ElMessage.success(value ? '流程已启用' : '流程已停用')
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    row.__switching = false
  }
}

async function removeFlow(row: AdminFlow): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定要删除「${row.display_name}」吗？\n只会从门户移除，不会删除 Prefect 部署。`,
      '删除流程',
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
    await api.delete(`/admin/flows/${row.id}`)
    ElMessage.success('已删除')
    await loadFlows()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}

function openDetail(id: string): void {
  router.push(`/admin/flows/${id}`)
}

onMounted(loadFlows)
</script>
