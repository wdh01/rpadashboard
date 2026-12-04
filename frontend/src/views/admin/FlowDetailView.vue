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

        <el-tab-pane label="运行参数" name="parameters" lazy>
          <div
            style="display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin: 8px 0 14px"
          >
            <div class="muted">
              运行时会把这些参数传给流程，可用于识别通知对象、填写业务条件等。
            </div>
            <div class="page-actions">
              <el-button size="small" :loading="paramsLoading" @click="loadParameters">
                刷新
              </el-button>
              <el-button
                size="small"
                :disabled="suggested.length === 0"
                @click="importSchemaParams"
              >
                从流程读取参数
              </el-button>
              <el-button type="primary" :loading="paramsSaving" @click="saveParameters">
                保存参数
              </el-button>
            </div>
          </div>

          <el-alert
            v-if="!paramsLoading && schemaParameters.length === 0"
            type="warning"
            show-icon
            :closable="false"
            style="margin-bottom: 14px"
            title="该流程目前没有声明任何运行参数。配置并向流程传参前，请先在流程函数中声明参数，否则运行会失败。"
          />

          <el-table :data="paramDefs" size="small">
            <el-table-column label="顺序" width="110">
              <template #default="{ $index }">
                <el-button
                  text
                  size="small"
                  :disabled="$index === 0"
                  @click="moveParam($index, -1)"
                >
                  上移
                </el-button>
                <el-button
                  text
                  size="small"
                  :disabled="$index === paramDefs.length - 1"
                  @click="moveParam($index, 1)"
                >
                  下移
                </el-button>
              </template>
            </el-table-column>
            <el-table-column label="参数名" width="170">
              <template #default="{ row }">
                <span class="mono">{{ row.name }}</span>
                <el-tag
                  v-if="!declaredParams.includes(row.name)"
                  type="warning"
                  size="small"
                  effect="plain"
                  style="margin-left: 6px"
                >
                  未声明
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="label" label="显示名称" width="150" />
            <el-table-column label="类型" width="100">
              <template #default="{ row }">{{ paramTypeLabel(row.type) }}</template>
            </el-table-column>
            <el-table-column label="取值来源" width="130">
              <template #default="{ row }">{{ paramSourceLabel(row.source) }}</template>
            </el-table-column>
            <el-table-column label="必填" width="70" align="center">
              <template #default="{ row }">
                <el-tag v-if="row.required" type="warning" size="small" effect="plain">必填</el-tag>
                <span v-else class="muted">否</span>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="140" fixed="right">
              <template #default="{ $index, row }">
                <el-button text type="primary" size="small" @click="openParamDialog(row, $index)">
                  编辑
                </el-button>
                <el-button text type="danger" size="small" @click="removeParam($index)">
                  删除
                </el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="还没有运行参数" :image-size="60" />
            </template>
          </el-table>

          <div style="display: flex; gap: 10px; margin-top: 12px; flex-wrap: wrap">
            <el-button @click="openParamDialog()">
              <el-icon style="margin-right: 6px"><Plus /></el-icon>
              新增参数
            </el-button>
            <el-button @click="addUserIdParam">添加用户ID参数</el-button>
          </div>

          <el-divider />

          <div
            style="
              display: flex;
              align-items: flex-start;
              justify-content: space-between;
              gap: 12px;
              flex-wrap: wrap;
            "
          >
            <div>
              <div style="font-weight: 600; margin-bottom: 4px">运行标签</div>
              <div class="form-tip">
                每次运行会固定带上 rpa-portal，这里可以追加业务标签，例如 feishu_bot。
              </div>
            </div>
            <el-select
              v-model="runTags"
              multiple
              filterable
              allow-create
              default-first-option
              placeholder="输入标签后回车"
              style="width: 320px"
            >
              <el-option v-for="tag in runTags" :key="tag" :label="tag" :value="tag" />
            </el-select>
          </div>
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
              <h3 style="margin: 0; font-size: 16px; color: var(--app-heading)">附件</h3>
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
              <h3 style="margin: 0; font-size: 16px; color: var(--app-heading)">历史版本</h3>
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

    <el-dialog
      v-model="paramDialogVisible"
      :title="paramEditingIndex === null ? '新增运行参数' : '编辑运行参数'"
      width="640px"
      destroy-on-close
    >
      <el-form label-width="110px">
        <el-form-item label="参数名" required>
          <el-input
            v-model="paramForm.name"
            :disabled="paramEditingIndex !== null"
            maxlength="64"
            placeholder="例如：userId"
          />
          <div class="form-tip">传给流程代码的参数名，只能包含字母、数字和下划线。</div>
        </el-form-item>
        <el-form-item label="显示名称" required>
          <el-input v-model="paramForm.label" maxlength="100" placeholder="例如：用户ID" />
        </el-form-item>
        <el-form-item label="类型">
          <el-select
            v-model="paramForm.type"
            :disabled="paramForm.source !== 'input' && paramForm.source !== 'fixed'"
            style="width: 100%"
            @change="onParamTypeChange"
          >
            <el-option
              v-for="item in paramTypes"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="取值来源">
          <el-select v-model="paramForm.source" style="width: 100%" @change="onParamSourceChange">
            <el-option
              v-for="item in paramSources"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
          <div class="form-tip">{{ paramSourceHint }}</div>
        </el-form-item>
        <el-form-item label="必填">
          <el-switch v-model="paramForm.required" />
          <span class="form-tip" style="margin-left: 10px">不填写时不能运行</span>
        </el-form-item>

        <template v-if="paramForm.source === 'input' || paramForm.source === 'fixed'">
          <el-form-item :label="paramForm.source === 'fixed' ? '固定值' : '默认值'">
            <el-select
              v-if="paramForm.type === 'select'"
              v-model="paramForm.default"
              clearable
              placeholder="不设置则运行时可选择"
              style="width: 100%"
            >
              <el-option
                v-for="option in paramForm.options"
                :key="option.value"
                :label="option.label"
                :value="option.value"
              />
            </el-select>
            <el-switch v-else-if="paramForm.type === 'boolean'" v-model="paramForm.default" />
            <el-input-number
              v-else-if="paramForm.type === 'number'"
              v-model="paramForm.default"
              :min="paramForm.min ?? undefined"
              :max="paramForm.max ?? undefined"
            />
            <el-date-picker
              v-else-if="paramForm.type === 'date'"
              v-model="paramForm.default"
              type="date"
              value-format="YYYY-MM-DD"
              placeholder="选择日期"
            />
            <el-input
              v-else
              v-model="paramForm.default"
              :type="paramForm.type === 'textarea' ? 'textarea' : 'text'"
              :rows="paramForm.type === 'textarea' ? 3 : undefined"
            />
          </el-form-item>

          <el-form-item v-if="paramForm.type === 'select'" label="下拉选项">
            <div style="width: 100%">
              <div
                v-for="(option, index) in paramForm.options"
                :key="index"
                style="display: flex; gap: 8px; margin-bottom: 8px"
              >
                <el-input v-model="option.value" placeholder="值" style="flex: 1" />
                <el-input v-model="option.label" placeholder="显示文字" style="flex: 1" />
                <el-button text type="danger" @click="paramForm.options.splice(index, 1)">
                  删除
                </el-button>
              </div>
              <el-button size="small" @click="paramForm.options.push({ value: '', label: '' })">
                增加选项
              </el-button>
            </div>
          </el-form-item>

          <el-form-item v-if="paramForm.type === 'number'" label="取值范围">
            <el-input-number v-model="paramForm.min" placeholder="最小" />
            <span style="margin: 0 8px">~</span>
            <el-input-number v-model="paramForm.max" placeholder="最大" />
          </el-form-item>

          <el-form-item
            v-if="paramForm.type === 'text' || paramForm.type === 'textarea'"
            label="最大长度"
          >
            <el-input-number v-model="paramForm.max_length" :min="1" :max="2000" />
            <span class="form-tip" style="margin-left: 8px">留空表示不限制</span>
          </el-form-item>

          <el-form-item v-if="paramForm.source === 'input'" label="输入提示">
            <el-input v-model="paramForm.placeholder" maxlength="200" />
          </el-form-item>
          <el-form-item v-if="paramForm.source === 'input'" label="说明文字">
            <el-input v-model="paramForm.help" type="textarea" :rows="2" maxlength="500" />
          </el-form-item>
        </template>

        <el-form-item v-if="paramForm.source === 'fixed'" label="业务端显示">
          <el-switch v-model="paramForm.hidden" />
          <span class="form-tip" style="margin-left: 10px">
            开启后业务端看不到该参数，只由后台固定传入
          </span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="paramDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitParam">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ArrowLeft, Plus, Upload } from '@element-plus/icons-vue'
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
import type {
  AdminFlowDetail,
  AdminUser,
  Attachment,
  FlowParamDef,
  FlowParamOption,
  FlowParamSource,
  FlowParamType,
  FlowParametersResponse,
} from '@/types'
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

const paramsLoading = ref(false)
const paramsSaving = ref(false)
const paramDefs = ref<FlowParamDef[]>([])
const runTags = ref<string[]>([])
const suggested = ref<FlowParamDef[]>([])
const schemaParameters = ref<string[]>([])
const declaredParams = computed(() => schemaParameters.value)

const paramDialogVisible = ref(false)
const paramEditingIndex = ref<number | null>(null)

const paramTypes: Array<{ value: FlowParamType; label: string }> = [
  { value: 'text', label: '单行文本' },
  { value: 'textarea', label: '多行文本' },
  { value: 'select', label: '下拉选择' },
  { value: 'number', label: '数字' },
  { value: 'boolean', label: '是 / 否' },
  { value: 'date', label: '日期' },
]

const paramSources: Array<{ value: FlowParamSource; label: string }> = [
  { value: 'input', label: '业务端填写' },
  { value: 'executor_user_id', label: '执行者用户ID' },
  { value: 'executor_name', label: '执行者姓名' },
  { value: 'operator', label: '操作账号' },
  { value: 'fixed', label: '固定值' },
]

interface ParamFormState {
  name: string
  label: string
  type: FlowParamType
  source: FlowParamSource
  required: boolean
  // 默认值/固定值，类型随字段类型变化
  default: any
  placeholder: string
  help: string
  options: FlowParamOption[]
  max_length: number | null
  min: number | null
  max: number | null
  hidden: boolean
}

function emptyParamForm(): ParamFormState {
  return {
    name: '',
    label: '',
    type: 'text',
    source: 'input',
    required: true,
    default: '',
    placeholder: '',
    help: '',
    options: [],
    max_length: null,
    min: null,
    max: null,
    hidden: false,
  }
}

const paramForm = reactive<ParamFormState>(emptyParamForm())

const paramSourceHint = computed(() => {
  if (paramForm.source === 'input') return '运行弹窗中由业务端填写或选择。'
  if (paramForm.source === 'executor_user_id') {
    return '自动取所选执行者档案上的业务用户ID，可用于飞书/企微结果通知。'
  }
  if (paramForm.source === 'executor_name') return '自动取所选执行者的姓名。'
  if (paramForm.source === 'operator') return '自动取当前登录账号的显示名称。'
  return '由后台固定传入，业务端不可修改。'
})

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

async function loadParameters(): Promise<void> {
  if (!flowId.value) return
  paramsLoading.value = true
  try {
    const { data } = await api.get<FlowParametersResponse>(
      `/admin/flows/${flowId.value}/parameters`,
    )
    paramDefs.value = data.defs
    runTags.value = data.tags
    suggested.value = data.suggested
    schemaParameters.value = data.schema_parameters
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    paramsLoading.value = false
  }
}

async function saveParameters(): Promise<void> {
  if (!flowId.value) return
  paramsSaving.value = true
  try {
    const { data } = await api.put<{ defs: FlowParamDef[]; tags: string[] }>(
      `/admin/flows/${flowId.value}/parameters`,
      { defs: paramDefs.value, tags: runTags.value },
    )
    paramDefs.value = data.defs
    runTags.value = data.tags
    ElMessage.success('运行参数已保存')
    await loadParameters()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    paramsSaving.value = false
  }
}

function paramTypeLabel(value: string): string {
  return paramTypes.find((item) => item.value === value)?.label || value
}

function paramSourceLabel(value: string): string {
  return paramSources.find((item) => item.value === value)?.label || value
}

function openParamDialog(def?: FlowParamDef, index?: number): void {
  if (def && index !== undefined) {
    paramEditingIndex.value = index
    paramForm.name = def.name
    paramForm.label = def.label
    paramForm.type = def.type
    paramForm.source = def.source
    paramForm.required = def.required
    paramForm.default = def.default ?? ''
    paramForm.placeholder = def.placeholder
    paramForm.help = def.help
    paramForm.options = def.options.map((item) => ({ ...item }))
    paramForm.max_length = def.max_length
    paramForm.min = def.min
    paramForm.max = def.max
    paramForm.hidden = def.hidden
  } else {
    paramEditingIndex.value = null
    Object.assign(paramForm, emptyParamForm())
  }
  paramDialogVisible.value = true
}

function onParamTypeChange(): void {
  if (paramForm.type === 'boolean') {
    paramForm.default = typeof paramForm.default === 'boolean' ? paramForm.default : false
  } else if (paramForm.type === 'number') {
    paramForm.default = ''
    paramForm.max_length = null
  } else if (paramForm.type === 'select') {
    paramForm.default = ''
    paramForm.max_length = null
    if (paramForm.options.length === 0) {
      paramForm.options.push({ value: '', label: '' })
    }
  } else {
    paramForm.default = ''
    paramForm.min = null
    paramForm.max = null
  }
  if (paramForm.type !== 'select') {
    paramForm.options = []
  }
}

function onParamSourceChange(): void {
  if (paramForm.source !== 'input' && paramForm.source !== 'fixed') {
    paramForm.type = 'text'
    paramForm.default = ''
    paramForm.options = []
    paramForm.max_length = null
    paramForm.min = null
    paramForm.max = null
  }
  if (paramForm.source === 'fixed') {
    paramForm.required = true
  }
}

function submitParam(): void {
  const name = paramForm.name.trim()
  if (!/^[A-Za-z_][A-Za-z0-9_]{0,63}$/.test(name)) {
    ElMessage.warning('参数名只能包含字母、数字和下划线，且不能以数字开头')
    return
  }
  if (
    paramDefs.value.some(
      (item, index) => item.name === name && index !== paramEditingIndex.value,
    )
  ) {
    ElMessage.warning(`参数名「${name}」已存在`)
    return
  }
  if (!paramForm.label.trim()) {
    ElMessage.warning('请填写显示名称')
    return
  }

  let options: FlowParamOption[] = []
  if (paramForm.type === 'select') {
    options = paramForm.options
      .map((item) => ({
        value: item.value.trim(),
        label: item.label.trim() || item.value.trim(),
      }))
      .filter((item) => item.value)
    if (options.length === 0) {
      ElMessage.warning('下拉选择至少要配置一个选项')
      return
    }
  }

  const payload: FlowParamDef = {
    name,
    label: paramForm.label.trim(),
    type: paramForm.type,
    source: paramForm.source,
    required: paramForm.required,
    default: paramForm.source === 'executor_user_id' ||
      paramForm.source === 'executor_name' ||
      paramForm.source === 'operator'
      ? null
      : paramForm.default,
    placeholder: paramForm.source === 'input' ? paramForm.placeholder.trim() : '',
    help: paramForm.source === 'input' ? paramForm.help.trim() : '',
    options,
    max_length: paramForm.max_length,
    min: paramForm.min,
    max: paramForm.max,
    hidden: paramForm.source === 'fixed' ? paramForm.hidden : false,
    order: paramEditingIndex.value ?? paramDefs.value.length,
  }

  if (paramEditingIndex.value !== null) {
    paramDefs.value.splice(paramEditingIndex.value, 1, payload)
  } else {
    paramDefs.value.push(payload)
  }
  paramDialogVisible.value = false
}

async function removeParam(index: number): Promise<void> {
  const item = paramDefs.value[index]
  if (!item) return
  try {
    await ElMessageBox.confirm(`确定要删除参数「${item.label || item.name}」吗？`, '删除参数', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  paramDefs.value.splice(index, 1)
  paramDefs.value = paramDefs.value.map((def, order) => ({ ...def, order }))
}

function moveParam(index: number, delta: number): void {
  const target = index + delta
  if (target < 0 || target >= paramDefs.value.length) return
  const list = [...paramDefs.value]
  ;[list[index], list[target]] = [list[target], list[index]]
  paramDefs.value = list.map((item, order) => ({ ...item, order }))
}

function addUserIdParam(): void {
  if (paramDefs.value.some((item) => item.name === 'userId')) {
    ElMessage.warning('已经存在 userId 参数')
    return
  }
  paramDefs.value.push({
    name: 'userId',
    label: '用户ID',
    type: 'text',
    source: 'executor_user_id',
    required: true,
    default: null,
    placeholder: '',
    help: '',
    options: [],
    max_length: null,
    min: null,
    max: null,
    hidden: false,
    order: paramDefs.value.length,
  })
  ElMessage.success('已添加 userId 参数，保存后生效')
}

function importSchemaParams(): void {
  const existing = new Set(paramDefs.value.map((item) => item.name))
  let added = 0
  for (const item of suggested.value) {
    if (existing.has(item.name)) continue
    paramDefs.value.push({ ...item, order: paramDefs.value.length })
    existing.add(item.name)
    added += 1
  }
  if (added > 0) {
    ElMessage.success(`已导入 ${added} 个参数，请检查显示名称和必填设置后保存`)
  } else {
    ElMessage.info('没有新的参数可导入')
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
    loadParameters()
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
  loadParameters()
})
</script>
