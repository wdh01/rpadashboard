<template>
  <div>
    <div class="page-head">
      <div>
        <h2>系统设置</h2>
        <p>门户名称、公告和运行记录保留策略；系统状态用于排查 Prefect 连接问题。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="load">刷新</el-button>
      </div>
    </div>

    <el-card v-loading="loading" class="panel" shadow="never">
      <template #header>
        <span style="font-weight: 700">门户设置</span>
      </template>
      <el-form label-width="140px" style="max-width: 780px">
        <el-form-item label="门户名称">
          <el-input v-model="form.portal_name" maxlength="100" show-word-limit />
        </el-form-item>
        <el-form-item label="首页公告">
          <el-input
            v-model="form.announcement"
            type="textarea"
            :rows="4"
            maxlength="5000"
            show-word-limit
            placeholder="留空则不显示。可用于维护通知、使用提醒等。"
          />
        </el-form-item>
        <el-form-item label="记录保留天数">
          <el-input-number v-model="form.run_retention_days" :min="1" :max="3650" />
          <span class="form-tip" style="margin-left: 12px">
            超过天数的已结束运行记录会被自动清理
          </span>
        </el-form-item>
        <el-form-item label="允许停止外部运行">
          <div style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap">
            <el-switch v-model="form.allow_cancel_external" />
            <span class="form-tip">允许业务端停止在 Prefect 控制台手动发起的运行</span>
          </div>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="saving" @click="save">保存设置</el-button>
          <el-button :loading="cleaning" @click="cleanup">立即清理过期记录</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card v-loading="loading" class="panel" shadow="never">
      <template #header>
        <div style="display: flex; align-items: center; justify-content: space-between; gap: 12px">
          <span style="font-weight: 700">系统状态</span>
          <div class="tag-row">
            <el-tag v-if="system" :type="system.prefect_ok ? 'success' : 'danger'" effect="plain">
              Prefect {{ system.prefect_ok ? '正常' : '异常' }}
            </el-tag>
            <el-tag v-else type="info" effect="plain">Prefect 检查中</el-tag>
            <el-tag
              v-if="system"
              :type="system.worker_online ? 'success' : 'warning'"
              effect="plain"
            >
              Worker {{ system.worker_online ? '在线' : '离线' }}
            </el-tag>
            <el-tag v-else type="info" effect="plain">Worker 检查中</el-tag>
          </div>
        </div>
      </template>

      <div v-if="system" class="deployment-grid">
        <div class="deployment-item">
          <div class="label">Prefect 版本</div>
          <div class="value">{{ system.prefect_version || '—' }}</div>
        </div>
        <div class="deployment-item">
          <div class="label">Prefect API</div>
          <div class="value mono">{{ system.prefect_url }}</div>
        </div>
        <div class="deployment-item">
          <div class="label">工作池</div>
          <div class="value">{{ system.work_pool || '—' }}</div>
        </div>
        <div class="deployment-item">
          <div class="label">部署数量</div>
          <div class="value">{{ system.deployment_count }}</div>
        </div>
        <div class="deployment-item">
          <div class="label">后端版本</div>
          <div class="value">{{ system.app_version }}</div>
        </div>
        <div class="deployment-item">
          <div class="label">数据库</div>
          <div class="value mono">{{ system.database_url }}</div>
        </div>
        <div class="deployment-item">
          <div class="label">上传目录</div>
          <div class="value mono">{{ system.upload_dir }}</div>
        </div>
        <div class="deployment-item">
          <div class="label">Prefect 控制台</div>
          <div class="value">
            <el-link
              v-if="system.prefect_ui_url"
              type="primary"
              :href="system.prefect_ui_url"
              target="_blank"
            >
              {{ system.prefect_ui_url }}
            </el-link>
            <span v-else>—</span>
          </div>
        </div>
      </div>

      <el-alert
        v-if="system?.prefect_error"
        style="margin-top: 16px"
        :title="`Prefect 连接错误：${system.prefect_error}`"
        type="error"
        show-icon
        :closable="false"
      />
      <p class="form-tip" style="margin-top: 16px">
        Prefect 地址、API Key 等敏感配置在 backend/.env 中修改，保存后重启服务生效。
      </p>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'

import api, { errorMessage } from '@/api'
import type { SystemInfo, SystemSettings } from '@/types'

const loading = ref(false)
const saving = ref(false)
const cleaning = ref(false)
const system = ref<SystemInfo | null>(null)

const form = reactive<SystemSettings>({
  portal_name: 'RPA 流程中心',
  announcement: '',
  run_retention_days: 180,
  allow_cancel_external: true,
})

async function load(): Promise<void> {
  loading.value = true
  try {
    const { data } = await api.get<{ settings: SystemSettings; system: SystemInfo }>(
      '/admin/settings',
    )
    Object.assign(form, data.settings)
    system.value = data.system
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    loading.value = false
  }
}

async function save(): Promise<void> {
  if (!form.portal_name.trim()) {
    ElMessage.warning('请填写门户名称')
    return
  }
  saving.value = true
  try {
    await api.put('/admin/settings', {
      portal_name: form.portal_name.trim(),
      announcement: form.announcement,
      run_retention_days: form.run_retention_days,
      allow_cancel_external: form.allow_cancel_external,
    })
    ElMessage.success('设置已保存，门户名称和公告即时生效')
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    saving.value = false
  }
}

async function cleanup(): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定要清理超过 ${form.run_retention_days} 天的已结束运行记录吗？`,
      '清理运行记录',
      {
        type: 'warning',
        confirmButtonText: '清理',
        cancelButtonText: '取消',
      },
    )
  } catch {
    return
  }
  cleaning.value = true
  try {
    const { data } = await api.post<{ deleted: number }>('/admin/maintenance/cleanup')
    ElMessage.success(`已清理 ${data.deleted} 条运行记录`)
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    cleaning.value = false
  }
}

onMounted(load)
</script>
