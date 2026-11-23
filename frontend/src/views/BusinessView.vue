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
          <span class="user-chip">
            <el-icon><OfficeBuilding /></el-icon>
            {{ auth.isAdmin ? '管理员' : auth.departmentName || '未分配部门' }}
            <el-divider direction="vertical" />
            <el-icon><User /></el-icon>
            {{ auth.displayName }}
          </span>
          <el-button text @click="router.push('/task-data')">
            <el-icon style="margin-right: 4px"><DataLine /></el-icon>
            执行数据
          </el-button>
          <el-button text @click="router.push('/change-password')">修改密码</el-button>
          <el-button text @click="logout">退出</el-button>
        </div>
      </div>
    </header>

    <main class="content-wrap">
      <el-alert
        v-if="announcementVisible"
        :title="auth.config.announcement"
        type="info"
        show-icon
        @close="dismissAnnouncement"
      />

      <el-alert
        v-if="!flowsLoading && serviceError"
        title="任务服务暂时不可用，请稍后重试或联系管理员。"
        type="error"
        show-icon
        :closable="false"
      />

      <el-card v-loading="flowsLoading" class="control-card" shadow="never">
        <div v-if="!flowsLoading && flows.length === 0" class="empty-wrap">
          <el-empty description="暂无可使用的流程，请联系管理员分配" :image-size="110" />
        </div>
        <template v-else>
          <div class="control-grid">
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
                  <div style="display: flex; align-items: center; justify-content: space-between">
                    <span>{{ flow.display_name }}</span>
                    <el-tag
                      v-if="flow.active_run"
                      size="small"
                      type="warning"
                      effect="plain"
                      style="margin-left: 12px"
                    >
                      运行中
                    </el-tag>
                  </div>
                </el-option>
              </el-select>
            </div>

            <div class="field">
              <span class="field-label">执行者</span>
              <el-select
                v-model="executorId"
                placeholder="请选择执行者"
                filterable
                :disabled="executors.length === 0"
              >
                <el-option
                  v-for="executor in executors"
                  :key="executor.id"
                  :label="executor.name"
                  :value="executor.id"
                />
              </el-select>
            </div>

            <div class="actions">
              <el-button
                type="primary"
                size="large"
                :loading="running"
                :disabled="!canRun"
                @click="runFlow"
              >
                <el-icon style="margin-right: 6px"><VideoPlay /></el-icon>
                运行
              </el-button>
              <el-button
                type="danger"
                plain
                size="large"
                :loading="cancelling"
                :disabled="!canCancel"
                @click="cancelFlow"
              >
                <el-icon style="margin-right: 6px"><VideoPause /></el-icon>
                停止
              </el-button>
            </div>
          </div>

          <div v-if="selectedFlow" class="control-meta">
            <span>流程状态</span>
            <el-tag :type="businessStatus.type" effect="light" round>
              {{ businessStatus.label }}
            </el-tag>
            <el-button text size="small" @click="refreshCurrent">刷新状态</el-button>
          </div>
          <div v-if="selectedFlow?.description" class="muted" style="margin-top: 8px">
            {{ sanitizeBusinessText(selectedFlow.description) }}
          </div>
        </template>
      </el-card>

      <el-alert
        v-if="selectedFlow && !workerOnline"
        title="任务服务暂时不可用，流程暂时无法运行，请稍后重试或联系管理员。"
        type="warning"
        show-icon
        :closable="false"
      />

      <el-alert
        v-else-if="selectedFlow && deploymentStatus !== 'READY'"
        title="流程暂时不可用，请稍后重试或联系管理员。"
        type="warning"
        show-icon
        :closable="false"
      />

      <el-alert
        v-if="!executorsLoading && executors.length === 0"
        title="管理员还没有给本部门配置执行者，请联系管理员添加后再运行。"
        type="warning"
        show-icon
        :closable="false"
      />

      <el-card
        v-if="selectedFlow"
        v-loading="currentLoading && !current"
        class="status-card"
        :class="{ 'is-running': isActive }"
        shadow="never"
      >
        <template v-if="current">
          <div class="status-head">
            <div>
              <div class="status-title">
                <StatusTag :status="displayRun?.status || 'SUBMITTED'" />
                <span>{{ displayRun?.flow_name || selectedFlow.display_name }}</span>
                <el-tag v-if="displayRun?.is_external" type="info" size="small" effect="plain">
                  管理员发起
                </el-tag>
              </div>
              <div class="status-sub">{{ statusHint }}</div>
            </div>
            <div class="tag-row">
              <el-tag v-if="selectedFlow.allow_concurrent" type="warning" effect="plain">
                允许同时运行
              </el-tag>
            </div>
          </div>

          <div v-if="displayRun" class="status-grid">
            <div class="status-item">
              <div class="status-item-label">执行者</div>
              <div class="status-item-value">
                {{ displayRun.executor_name || (displayRun.is_external ? '管理员发起' : '—') }}
              </div>
            </div>
            <div class="status-item">
              <div class="status-item-label">提交时间</div>
              <div class="status-item-value">{{ formatDateTime(displayRun.submitted_at) }}</div>
            </div>
            <div class="status-item">
              <div class="status-item-label">开始时间</div>
              <div class="status-item-value">{{ formatDateTime(displayRun.started_at) }}</div>
            </div>
            <div class="status-item">
              <div class="status-item-label">耗时</div>
              <div class="status-item-value">{{ formatDuration(liveDuration) }}</div>
            </div>
          </div>

          <div v-else class="status-sub" style="margin-top: 16px">
            选择执行者后点击「运行」开始执行流程。
          </div>

          <div
            v-if="displayStateMessage"
            class="status-message"
            :class="{ 'is-error': isFailure }"
          >
            <div style="display: flex; justify-content: space-between; gap: 12px">
              <span>{{ displayStateMessage }}</span>
              <el-button text size="small" @click="copyMessage(displayStateMessage)">
                复制
              </el-button>
            </div>
          </div>

          <el-alert
            v-if="cancelStuck"
            style="margin-top: 14px"
            title="停止请求已发送超过 2 分钟，任务可能没有响应，请联系管理员。"
            type="warning"
            show-icon
            :closable="false"
          />

          <div
            v-if="isActive && current.latest && current.active && current.latest.id !== current.active.id"
            class="latest-line"
          >
            <span>最近一次：</span>
            <StatusTag :status="current.latest.status" />
            <span>{{ formatDateTime(current.latest.submitted_at) }}</span>
            <span>执行者 {{ current.latest.executor_name || '—' }}</span>
            <span>耗时 {{ formatDuration(current.latest.duration_seconds) }}</span>
          </div>
        </template>
      </el-card>

      <el-card v-if="selectedFlow" v-loading="docLoading" class="doc-card" shadow="never">
        <template #header>
          <div style="display: flex; align-items: center; justify-content: space-between; gap: 12px">
            <span>使用说明</span>
            <span v-if="doc?.updated_at" class="muted" style="font-weight: 400">
              更新于 {{ formatDateTime(doc.updated_at) }}
            </span>
          </div>
        </template>
        <DocViewer :doc-html="doc?.doc_html || ''" :attachments="doc?.attachments || []" />
      </el-card>
    </main>
  </div>
</template>

<script setup lang="ts">
import {
  DataLine,
  Monitor,
  OfficeBuilding,
  User,
  VideoPause,
  VideoPlay,
} from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import api, { businessErrorMessage } from '@/api'
import DocViewer from '@/components/DocViewer.vue'
import StatusTag from '@/components/StatusTag.vue'
import { useAuthStore } from '@/stores/auth'
import type {
  CurrentState,
  DocData,
  Executor,
  FlowSummary,
} from '@/types'
import {
  copyText,
  formatDateTime,
  formatDuration,
  parseUtc,
  sanitizeBusinessText,
  statusMeta,
  uuid,
} from '@/utils'

const auth = useAuthStore()
const router = useRouter()

const flows = ref<FlowSummary[]>([])
const flowsLoading = ref(true)
const serviceError = ref('')
const selectedFlowId = ref('')

const executors = ref<Executor[]>([])
const executorsLoading = ref(false)
const executorId = ref<number | null>(null)

const current = ref<CurrentState | null>(null)
const currentLoading = ref(false)
const doc = ref<DocData | null>(null)
const docLoading = ref(false)

const running = ref(false)
const cancelling = ref(false)
const now = ref(Date.now())
const announcementDismissed = ref(sessionStorage.getItem('rpa_announcement_dismissed') === '1')

let pollTimer: number | undefined
let clockTimer: number | undefined
let currentErrorShown = false

const selectedFlow = computed(
  () => flows.value.find((item) => item.id === selectedFlowId.value) || null,
)

const displayRun = computed(() => current.value?.active || current.value?.latest || null)
const activeRun = computed(() => current.value?.active || null)
const isActive = computed(() => Boolean(activeRun.value))
const isFailure = computed(() =>
  ['FAILED', 'CRASHED'].includes((displayRun.value?.status || '').toUpperCase()),
)

const deploymentStatus = computed(
  () => current.value?.deployment_status || selectedFlow.value?.deployment_status || 'UNKNOWN',
)

const businessStatus = computed<{
  label: string
  type: 'success' | 'warning' | 'danger' | 'info'
}>(() => {
  const status = deploymentStatus.value
  if (status === 'READY') return { label: '可运行', type: 'success' }
  if (status === 'PAUSED') return { label: '已暂停', type: 'warning' }
  if (status === 'MISSING') return { label: '暂不可用', type: 'danger' }
  return { label: '暂不可用', type: 'info' }
})

const displayStateMessage = computed(() =>
  sanitizeBusinessText(displayRun.value?.state_message || ''),
)

const workerOnline = computed(() => {
  if (current.value) return current.value.worker_online
  return selectedFlow.value?.worker_online ?? false
})

const canRun = computed(() => {
  if (!selectedFlow.value || !executorId.value || running.value) return false
  return current.value ? current.value.can_run : selectedFlow.value.can_run
})

const canCancel = computed(
  () =>
    Boolean(current.value?.can_cancel) &&
    !cancelling.value &&
    !running.value &&
    (displayRun.value?.status || '').toUpperCase() !== 'CANCELLING',
)

const announcementVisible = computed(
  () => Boolean(auth.config.announcement) && !announcementDismissed.value,
)

const liveDuration = computed(() => {
  const run = displayRun.value
  if (!run) return null
  if (run.started_at && !run.ended_at) {
    const start = parseUtc(run.started_at)
    if (start) {
      return Math.max(0, Math.floor((now.value - start.getTime()) / 1000))
    }
  }
  return run.duration_seconds
})

const cancelStuck = computed(() => {
  const run = displayRun.value
  if (!run || run.status !== 'CANCELLING' || !run.cancel_requested_at) return false
  const requested = parseUtc(run.cancel_requested_at)
  if (!requested) return false
  return now.value - requested.getTime() > 120_000
})

const statusHint = computed(() => {
  const run = displayRun.value
  if (!run) return '选择执行者后点击「运行」开始执行流程。'
  const status = (run.status || '').toUpperCase()
  if (isActive.value) {
    if (status === 'SCHEDULED' || status === 'PENDING') {
      return '任务已提交，正在排队，通常需要 30 秒左右。'
    }
    if (status === 'CANCELLING') {
      return '已发送停止请求，正在等待任务结束。'
    }
    if (status === 'RUNNING') {
      return '流程正在执行，请保持页面打开；也可以点击「停止」请求取消。'
    }
  }
  if (status === 'COMPLETED') {
    return `最近一次运行已完成（提交于 ${formatDateTime(run.submitted_at)}）。`
  }
  if (status === 'FAILED' || status === 'CRASHED') {
    return `最近一次运行失败（提交于 ${formatDateTime(run.submitted_at)}），请查看下方错误信息。`
  }
  if (status === 'CANCELLED') {
    return `最近一次运行已取消（提交于 ${formatDateTime(run.submitted_at)}）。`
  }
  return `最近一次运行状态：${statusMeta(status).label}。`
})

async function loadFlows(): Promise<void> {
  flowsLoading.value = true
  try {
    const { data } = await api.get<{
      flows: FlowSummary[]
      prefect_ok: boolean
      prefect_error: string | null
    }>('/flows')
    flows.value = data.flows
    serviceError.value = data.prefect_ok ? '' : data.prefect_error || '任务服务不可用'
    if (!flows.value.some((item) => item.id === selectedFlowId.value)) {
      selectedFlowId.value = flows.value[0]?.id || ''
    }
  } catch (error) {
    serviceError.value = businessErrorMessage(error)
    flows.value = []
  } finally {
    flowsLoading.value = false
  }
}

async function loadExecutors(): Promise<void> {
  executorsLoading.value = true
  try {
    const { data } = await api.get<{ executors: Executor[] }>('/executors')
    executors.value = data.executors
    if (!executors.value.some((item) => item.id === executorId.value)) {
      executorId.value = executors.value[0]?.id ?? null
    }
  } catch (error) {
    ElMessage.error(businessErrorMessage(error))
    executors.value = []
    executorId.value = null
  } finally {
    executorsLoading.value = false
  }
}

async function loadDoc(flowId: string): Promise<void> {
  docLoading.value = true
  try {
    const { data } = await api.get<DocData>(`/flows/${flowId}/doc`)
    doc.value = data
  } catch (error) {
    doc.value = null
    ElMessage.error(businessErrorMessage(error))
  } finally {
    docLoading.value = false
  }
}

async function loadCurrent(flowId = selectedFlowId.value): Promise<void> {
  if (!flowId) return
  currentLoading.value = true
  try {
    const { data } = await api.get<CurrentState>(`/flows/${flowId}/current`)
    if (flowId === selectedFlowId.value) {
      current.value = data
      currentErrorShown = false
      if (data.prefect_ok) {
        serviceError.value = ''
      } else {
        serviceError.value = data.prefect_error || '任务服务不可用'
      }
      const summary = flows.value.find((item) => item.id === flowId)
      if (summary) {
        summary.can_run = data.can_run
        summary.can_cancel = data.can_cancel
        summary.deployment_status = data.deployment_status
        summary.worker_online = data.worker_online
        summary.active_run = data.active
      }
    }
  } catch (error) {
    if (!currentErrorShown) {
      currentErrorShown = true
      ElMessage.error(businessErrorMessage(error))
    }
  } finally {
    currentLoading.value = false
  }
}

function schedulePoll(): void {
  if (pollTimer) window.clearTimeout(pollTimer)
  const delay = isActive.value ? 3000 : 15000
  pollTimer = window.setTimeout(async () => {
    if (selectedFlowId.value) {
      await loadCurrent()
    }
    schedulePoll()
  }, delay)
}

async function refreshCurrent(): Promise<void> {
  await loadCurrent()
  ElMessage.success('状态已刷新')
}

async function runFlow(): Promise<void> {
  const flow = selectedFlow.value
  if (!flow || !executorId.value) return

  const executor = executors.value.find((item) => item.id === executorId.value)
  try {
    await ElMessageBox.confirm(
      `确定要运行「${flow.display_name}」吗？\n执行者：${executor?.name || '—'}`,
      '确认运行',
      {
        type: 'warning',
        confirmButtonText: '运行',
        cancelButtonText: '取消',
      },
    )
  } catch {
    return
  }

  running.value = true
  try {
    await api.post(`/flows/${flow.id}/run`, {
      executor_id: executorId.value,
      client_token: uuid(),
    })
    ElMessage.success('已提交，正在排队')
    await Promise.all([loadCurrent(), loadFlows()])
  } catch (error) {
    ElMessage.error(businessErrorMessage(error))
    await loadCurrent()
  } finally {
    running.value = false
    schedulePoll()
  }
}

async function cancelFlow(): Promise<void> {
  const run = activeRun.value
  const flow = selectedFlow.value
  if (!run || !flow) return

  try {
    await ElMessageBox.confirm(
      '确定要停止当前运行吗？停止请求发出后，需要一点时间响应。',
      '确认停止',
      {
        type: 'warning',
        confirmButtonText: '停止',
        cancelButtonText: '返回',
      },
    )
  } catch {
    return
  }

  cancelling.value = true
  try {
    await api.post(`/flows/${flow.id}/cancel`, {
      prefect_flow_run_id: run.prefect_flow_run_id,
    })
    ElMessage.success('已发送停止请求')
    await loadCurrent()
  } catch (error) {
    ElMessage.error(businessErrorMessage(error))
    await loadCurrent()
  } finally {
    cancelling.value = false
    schedulePoll()
  }
}

function dismissAnnouncement(): void {
  announcementDismissed.value = true
  sessionStorage.setItem('rpa_announcement_dismissed', '1')
}

async function copyMessage(message: string): Promise<void> {
  await copyText(message)
  ElMessage.success('已复制')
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
  current.value = null
  doc.value = null
  if (!flowId) return
  await Promise.all([loadDoc(flowId), loadCurrent(flowId)])
  schedulePoll()
})

onMounted(async () => {
  await Promise.all([loadFlows(), loadExecutors()])
  if (selectedFlowId.value) {
    await Promise.all([loadDoc(selectedFlowId.value), loadCurrent(selectedFlowId.value)])
  }
  schedulePoll()
  clockTimer = window.setInterval(() => {
    now.value = Date.now()
  }, 1000)
  document.addEventListener('visibilitychange', onVisibilityChange)
})

function onVisibilityChange(): void {
  if (!document.hidden && selectedFlowId.value) {
    loadCurrent()
  }
}

onBeforeUnmount(() => {
  if (pollTimer) window.clearTimeout(pollTimer)
  if (clockTimer) window.clearInterval(clockTimer)
  document.removeEventListener('visibilitychange', onVisibilityChange)
})
</script>
