<template>
  <div v-loading="loading">
    <div class="page-head">
      <div>
        <el-button text @click="router.push('/admin/flows')" style="padding-left: 0">
          <el-icon><ArrowLeft /></el-icon>
          返回流程列表
        </el-button>
        <h2>{{ detail?.flow.display_name || '流程详情' }}</h2>
        <p>
          <span class="mono">{{ detail?.flow.deployment_name }}</span>
          <el-divider direction="vertical" />
          <StatusTag :status="detail?.deployment_status" kind="deployment" />
        </p>
      </div>
      <div class="page-actions">
        <el-button @click="router.push({ path: '/admin/runs', query: { flow_id: flowId } })">
          运行记录
        </el-button>
        <el-button type="danger" plain @click="removeFlow">删除流程</el-button>
      </div>
    </div>

    <el-card v-if="detail" class="panel" shadow="never">
      <el-tabs v-model="activeTab" @tab-change="onTabChange">
        <el-tab-pane label="基本设置" name="basic">
          <el-form label-width="110px" style="max-width: 720px; margin-top: 8px">
            <el-form-item label="显示名称" required>
              <el-input v-model="basic.display_name" maxlength="150" show-word-limit />
            </el-form-item>
            <el-form-item label="简短说明">
              <el-input
                v-model="basic.description"
                type="textarea"
                :rows="2"
                maxlength="2000"
                show-word-limit
              />
            </el-form-item>
            <el-form-item label="排序">
              <el-input-number v-model="basic.sort_order" :min="0" :max="9999" />
              <span class="form-tip" style="margin-left: 12px">数字越小越靠前</span>
            </el-form-item>
            <el-form-item label="启用">
              <div style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap">
                <el-switch v-model="basic.is_enabled" />
                <span class="form-tip">停用后业务端不可见</span>
              </div>
            </el-form-item>
            <el-form-item label="允许并发">
              <div style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap">
                <el-switch v-model="basic.allow_concurrent" />
                <span class="form-tip">关闭时同一流程只允许一个运行实例</span>
              </div>
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :loading="basicSaving" @click="saveBasic">
                保存设置
              </el-button>
            </el-form-item>
          </el-form>

          <el-divider />

          <div class="deployment-card">
            <div class="deployment-grid">
              <div class="deployment-item">
                <div class="label">Prefect 流程</div>
                <div class="value">{{ detail.flow.prefect_flow_name || '—' }}</div>
              </div>
              <div class="deployment-item">
                <div class="label">部署名称</div>
                <div class="value">{{ detail.flow.deployment_name }}</div>
              </div>
              <div class="deployment-item">
                <div class="label">工作池</div>
                <div class="value">{{ detail.flow.work_pool_name || '—' }}</div>
              </div>
              <div class="deployment-item">
                <div class="label">部署状态</div>
                <div class="value">
                  <StatusTag :status="detail.deployment_status" kind="deployment" />
                </div>
              </div>
              <div class="deployment-item">
                <div class="label">部署 ID</div>
                <div class="value">
                  <span class="mono">{{ detail.flow.deployment_id }}</span>
                  <el-button text size="small" @click="copy(detail.flow.deployment_id)">
                    复制
                  </el-button>
                </div>
              </div>
              <div class="deployment-item">
                <div class="label">门户流程 ID</div>
                <div class="value">
                  <span class="mono">{{ detail.flow.id }}</span>
                  <el-button text size="small" @click="copy(detail.flow.id)">复制</el-button>
                </div>
              </div>
            </div>
          </div>
          <p class="form-tip" style="margin-top: 12px">
            删除或停用流程不会影响 Prefect 部署；被删除的部署会在列表中显示为「未同步」。
          </p>
        </el-tab-pane>

        <el-tab-pane label="执行数据" name="task-data" lazy>
          <TaskSourceConfig v-if="flowId" :flow-id="flowId" />
        </el-tab-pane>

        <el-tab-pane label="可见账号" name="permissions">
          <div style="display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin: 8px 0 14px">
            <div class="muted">
              只有勾选的账号才能在业务端看到并运行此流程。
            </div>
            <div class="page-actions">
              <el-button size="small" @click="selectAllUsers">全选</el-button>
              <el-button size="small" @click="selectedUserIds = []">清空</el-button>
              <el-button type="primary" :loading="permissionsSaving" @click="savePermissions">
                保存可见范围
              </el-button>
            </div>
          </div>

          <el-checkbox-group v-model="selectedUserIds">
            <div v-if="groupedUsers.length === 0" class="empty-wrap">
              <el-empty description="还没有部门账号，请先在「账号管理」中创建" :image-size="80" />
            </div>
            <div v-for="group in groupedUsers" :key="group.name" class="dept-group checkbox-panel">
              <div class="dept-group-title">
                {{ group.name }}
                <span class="muted" style="font-weight: 400">
                  （{{ group.users.length }} 个账号）
                </span>
              </div>
              <div class="dept-options">
                <el-checkbox
                  v-for="user in group.users"
                  :key="user.id"
                  :value="user.id"
                  :disabled="!user.is_active"
                >
                  {{ user.display_name }}（{{ user.username }}）
                  <span v-if="!user.is_active" class="muted">已停用</span>
                </el-checkbox>
              </div>
            </div>
          </el-checkbox-group>
        </el-tab-pane>

        <el-tab-pane label="使用说明" name="doc">
          <div style="display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin: 8px 0 12px">
            <div class="muted">
              支持粘贴截图、上传图片和表格，保存后业务端立即可见。
            </div>
            <div class="page-actions">
              <span v-if="detail.flow.updated_at" class="muted">
                最近更新 {{ formatDateTime(detail.flow.updated_at) }}
              </span>
              <el-button type="primary" :loading="docSaving" @click="saveDoc">
                保存说明
              </el-button>
            </div>
          </div>

          <RichEditor v-if="detail" v-model="docHtml" :flow-id="flowId" :height="460" />

          <el-divider />

          <div class="page-head" style="margin-bottom: 8px">
            <div>
              <h3 style="margin: 0; font-size: 16px; color: #0f2b5b">附件</h3>
              <p class="muted" style="margin: 4px 0 0">
                可上传 PDF、Word、Excel、压缩包等，业务端可下载。
              </p>
            </div>
            <el-upload
              :http-request="uploadAttachment"
              :show-file-list="false"
              :disabled="uploading"
              accept=".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.txt,.csv,.zip,.7z,.rar,.png,.jpg,.jpeg,.gif,.webp"
            >
              <el-button :loading="uploading">
                <el-icon style="margin-right: 6px"><Upload /></el-icon>
                上传附件
              </el-button>
            </el-upload>
          </div>

          <el-table :data="detail.attachments" size="small">
            <el-table-column prop="original_name" label="文件名" min-width="260" />
            <el-table-column label="大小" width="110">
              <template #default="{ row }">{{ formatSize(row.size) }}</template>
            </el-table-column>
            <el-table-column label="上传时间" width="180">
              <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="150">
              <template #default="{ row }">
                <el-button text type="primary" size="small" @click="downloadAttachment(row)">
                  下载
                </el-button>
                <el-button text type="danger" size="small" @click="removeAttachment(row)">
                  删除
                </el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无附件" :image-size="60" />
            </template>
          </el-table>

          <el-divider />

          <div class="page-head" style="margin-bottom: 8px">
            <div>
              <h3 style="margin: 0; font-size: 16px; color: #0f2b5b">历史版本</h3>
              <p class="muted" style="margin: 4px 0 0">
                每次保存说明都会生成一个版本，最多保留最近 50 个。
              </p>
            </div>
          </div>

          <el-table :data="detail.versions" size="small" max-height="360">
            <el-table-column prop="version" label="版本" width="80" />
            <el-table-column label="大小" width="110">
              <template #default="{ row }">{{ formatSize(row.size) }}</template>
            </el-table-column>
            <el-table-column prop="created_by" label="修改人" width="140" />
            <el-table-column label="修改时间" width="180">
              <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="170">
              <template #default="{ row }">
                <el-button text type="primary" size="small" @click="previewVersion(row)">
                  预览
                </el-button>
                <el-button text type="warning" size="small" @click="restoreVersion(row)">
                  恢复
                </el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="还没有历史版本，保存一次说明后生成" :image-size="60" />
            </template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </el-card>

    <el-dialog v-model="previewVisible" title="版本预览" width="820px" top="5vh">
      <div class="version-preview doc-content" v-html="previewHtml"></div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ArrowLeft, Upload } from '@element-plus/icons-vue'
import {
  ElMessage,
  ElMessageBox,
  type UploadRequestOptions,
} from 'element-plus'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import api, { errorMessage } from '@/api'
import RichEditor from '@/components/RichEditor.vue'
import StatusTag from '@/components/StatusTag.vue'
import TaskSourceConfig from '@/components/TaskSourceConfig.vue'
import type { AdminFlowDetail, AdminUser, Attachment } from '@/types'
import { copyText, formatDateTime, formatSize } from '@/utils'

const route = useRoute()
const router = useRouter()

const flowId = computed(() => String(route.params.id || ''))
const loading = ref(false)
const detail = ref<AdminFlowDetail | null>(null)
const users = ref<AdminUser[]>([])
const activeTab = ref(String(route.query.tab || 'basic'))

const basicSaving = ref(false)
const permissionsSaving = ref(false)
const docSaving = ref(false)
const uploading = ref(false)

const basic = reactive({
  display_name: '',
  description: '',
  sort_order: 0,
  is_enabled: true,
  allow_concurrent: false,
})

const selectedUserIds = ref<number[]>([])
const docHtml = ref('')

const previewVisible = ref(false)
const previewHtml = ref('')

const groupedUsers = computed(() => {
  const map = new Map<string, AdminUser[]>()
  for (const user of users.value) {
    const key = user.department_name || '未分配部门'
    if (!map.has(key)) map.set(key, [])
    map.get(key)!.push(user)
  }
  return Array.from(map.entries()).map(([name, list]) => ({ name, users: list }))
})

async function loadDetail(): Promise<void> {
  loading.value = true
  try {
    const { data } = await api.get<AdminFlowDetail>(`/admin/flows/${flowId.value}`)
    detail.value = data
    basic.display_name = data.flow.display_name
    basic.description = data.flow.description
    basic.sort_order = data.flow.sort_order
    basic.is_enabled = data.flow.is_enabled
    basic.allow_concurrent = data.flow.allow_concurrent
    selectedUserIds.value = data.permissions.map((item) => item.user_id)
    docHtml.value = data.flow.doc_html || ''
  } catch (error) {
    ElMessage.error(errorMessage(error))
    detail.value = null
  } finally {
    loading.value = false
  }
}

async function loadUsers(): Promise<void> {
  try {
    const { data } = await api.get<{ users: AdminUser[] }>('/admin/users')
    users.value = data.users
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}

async function saveBasic(): Promise<void> {
  if (!basic.display_name.trim()) {
    ElMessage.warning('请填写显示名称')
    return
  }
  basicSaving.value = true
  try {
    await api.patch(`/admin/flows/${flowId.value}`, {
      display_name: basic.display_name.trim(),
      description: basic.description,
      sort_order: basic.sort_order,
      is_enabled: basic.is_enabled,
      allow_concurrent: basic.allow_concurrent,
    })
    ElMessage.success('设置已保存')
    await loadDetail()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    basicSaving.value = false
  }
}

function selectAllUsers(): void {
  selectedUserIds.value = users.value.filter((item) => item.is_active).map((item) => item.id)
}

async function savePermissions(): Promise<void> {
  permissionsSaving.value = true
  try {
    await api.put(`/admin/flows/${flowId.value}/permissions`, {
      user_ids: selectedUserIds.value,
    })
    ElMessage.success('可见范围已保存')
    await loadDetail()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    permissionsSaving.value = false
  }
}

async function saveDoc(): Promise<void> {
  docSaving.value = true
  try {
    const { data } = await api.put<{ changed: boolean; version: number | null }>(
      `/admin/flows/${flowId.value}/doc`,
      { doc_html: docHtml.value },
    )
    if (data.changed) {
      ElMessage.success(`使用说明已保存，版本 ${data.version}`)
    } else {
      ElMessage.info('内容没有变化')
    }
    await loadDetail()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    docSaving.value = false
  }
}

async function uploadAttachment(options: UploadRequestOptions): Promise<void> {
  uploading.value = true
  const form = new FormData()
  form.append('file', options.file)
  try {
    const { data } = await api.post(`/admin/flows/${flowId.value}/attachments`, form)
    options.onSuccess?.(data)
    ElMessage.success('附件已上传')
    await loadDetail()
  } catch (error) {
    options.onError?.(error as any)
    ElMessage.error(errorMessage(error))
  } finally {
    uploading.value = false
  }
}

async function downloadAttachment(row: Attachment): Promise<void> {
  window.open(row.download_url, '_blank', 'noopener')
}

async function removeAttachment(row: Attachment): Promise<void> {
  try {
    await ElMessageBox.confirm(`确定要删除附件「${row.original_name}」吗？`, '删除附件', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await api.delete(`/admin/flows/${flowId.value}/attachments/${row.id}`)
    ElMessage.success('附件已删除')
    await loadDetail()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}

function previewVersion(version: { doc_html: string }): void {
  previewHtml.value = version.doc_html || ''
  previewVisible.value = true
}

async function restoreVersion(version: { id: number; version: number }): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定要恢复到版本 ${version.version} 吗？恢复后会生成一个新版本。`,
      '恢复历史版本',
      {
        type: 'warning',
        confirmButtonText: '恢复',
        cancelButtonText: '取消',
      },
    )
  } catch {
    return
  }
  try {
    const { data } = await api.post<{ version: number; doc_html: string }>(
      `/admin/flows/${flowId.value}/versions/${version.id}/restore`,
    )
    docHtml.value = data.doc_html
    ElMessage.success(`已恢复到版本 ${version.version}，新版本 ${data.version}`)
    await loadDetail()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}

async function removeFlow(): Promise<void> {
  if (!detail.value) return
  try {
    await ElMessageBox.confirm(
      `确定要删除「${detail.value.flow.display_name}」吗？\n只会从门户移除，不会删除 Prefect 部署。`,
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
    await api.delete(`/admin/flows/${flowId.value}`)
    ElMessage.success('流程已删除')
    await router.replace('/admin/flows')
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}

async function copy(text: string): Promise<void> {
  await copyText(text)
  ElMessage.success('已复制')
}

function onTabChange(name: string | number): void {
  const value = String(name)
  const query = { ...route.query }
  if (value && value !== 'basic') {
    query.tab = value
  } else {
    delete query.tab
  }
  router.replace({ query })
}

watch(flowId, () => {
  if (flowId.value) {
    loadDetail()
    loadUsers()
  }
})

watch(
  () => route.query.tab,
  (value) => {
    if (typeof value === 'string' && value) {
      activeTab.value = value
    }
  },
)

onMounted(() => {
  loadDetail()
  loadUsers()
})
</script>
