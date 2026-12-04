<template>
  <div class="auth-page">
    <div class="auth-theme-toggle">
      <ThemeToggle />
    </div>
    <div style="width: 100%; max-width: 420px">
      <el-card class="auth-card" shadow="never">
        <div class="auth-logo">
          <el-icon><Monitor /></el-icon>
        </div>
        <h1 class="auth-title">{{ auth.config.portal_name }}</h1>
        <p class="auth-subtitle">RPA 流程运行与使用说明平台，请使用部门账号登录。</p>

        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          label-position="top"
          size="large"
          @submit.prevent="submit"
        >
          <el-form-item label="用户名" prop="username">
            <el-input
              ref="usernameRef"
              v-model="form.username"
              placeholder="请输入用户名"
              :prefix-icon="User"
              autocomplete="username"
              @keyup.enter="submit"
            />
          </el-form-item>
          <el-form-item label="密码" prop="password">
            <el-input
              v-model="form.password"
              type="password"
              show-password
              placeholder="请输入密码"
              :prefix-icon="Lock"
              autocomplete="current-password"
              @keyup.enter="submit"
            />
          </el-form-item>
          <el-button
            type="primary"
            size="large"
            style="width: 100%; height: 44px; font-weight: 600"
            :loading="loading"
            @click="submit"
          >
            登录
          </el-button>
        </el-form>

        <div class="auth-footer">版本 {{ auth.config.version || '1.0.0' }} · 内网使用</div>
      </el-card>

      <div v-if="auth.config.announcement" class="auth-announcement">
        <el-alert
          :title="auth.config.announcement"
          type="info"
          :closable="false"
          show-icon
        />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Lock, Monitor, User } from '@element-plus/icons-vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { errorMessage } from '@/api'
import ThemeToggle from '@/components/ThemeToggle.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const formRef = ref<FormInstance>()
const usernameRef = ref()
const loading = ref(false)

const form = reactive({
  username: '',
  password: '',
})

const rules: FormRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

onMounted(() => {
  if (!auth.config.version) {
    auth.fetchConfig()
  }
  setTimeout(() => usernameRef.value?.focus?.(), 100)
})

async function submit(): Promise<void> {
  if (loading.value) return
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  loading.value = true
  try {
    const user = await auth.login(form.username.trim(), form.password)
    if (user.must_change_password) {
      ElMessage.warning('首次登录请先修改初始密码')
      await router.replace('/change-password')
      return
    }
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
    const fallback = user.role === 'admin' ? '/admin' : '/'
    const target = redirect && redirect !== '/' ? redirect : fallback
    ElMessage.success('登录成功')
    await router.replace(target)
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    loading.value = false
  }
}
</script>
