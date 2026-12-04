<template>
  <div class="auth-page">
    <div class="auth-theme-toggle">
      <ThemeToggle />
    </div>
    <div style="width: 100%; max-width: 440px">
      <el-card class="auth-card" shadow="never">
        <div class="auth-logo">
          <el-icon><Lock /></el-icon>
        </div>
        <h1 class="auth-title">修改密码</h1>
        <p class="auth-subtitle">
          {{
            auth.user?.must_change_password
              ? '首次登录需要修改初始密码，修改后才能进入系统。'
              : '为了账号安全，请定期修改密码。'
          }}
        </p>

        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          label-position="top"
          size="large"
          @submit.prevent="submit"
        >
          <el-form-item label="当前密码" prop="old_password">
            <el-input
              v-model="form.old_password"
              type="password"
              show-password
              placeholder="请输入当前密码"
              autocomplete="current-password"
            />
          </el-form-item>
          <el-form-item label="新密码" prop="new_password">
            <el-input
              v-model="form.new_password"
              type="password"
              show-password
              placeholder="至少 8 位"
              autocomplete="new-password"
            />
          </el-form-item>
          <el-form-item label="确认新密码" prop="confirm_password">
            <el-input
              v-model="form.confirm_password"
              type="password"
              show-password
              placeholder="请再次输入新密码"
              autocomplete="new-password"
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
            保存新密码
          </el-button>
          <el-button
            v-if="!auth.user?.must_change_password"
            text
            style="width: 100%; margin-top: 10px"
            @click="router.back()"
          >
            返回
          </el-button>
          <el-button
            v-else
            text
            style="width: 100%; margin-top: 10px"
            @click="logout"
          >
            退出登录
          </el-button>
        </el-form>

        <div class="auth-footer">
          {{ auth.user?.department?.name || auth.user?.username }} · 版本
          {{ auth.config.version || '1.0.0' }}
        </div>
      </el-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Lock } from '@element-plus/icons-vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import api, { errorMessage } from '@/api'
import ThemeToggle from '@/components/ThemeToggle.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()

const formRef = ref<FormInstance>()
const loading = ref(false)
const form = reactive({
  old_password: '',
  new_password: '',
  confirm_password: '',
})

const rules: FormRules = {
  old_password: [{ required: true, message: '请输入当前密码', trigger: 'blur' }],
  new_password: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 8, max: 128, message: '密码长度至少 8 位', trigger: 'blur' },
  ],
  confirm_password: [
    { required: true, message: '请再次输入新密码', trigger: 'blur' },
    {
      validator: (_rule, value, callback) => {
        if (value !== form.new_password) {
          callback(new Error('两次输入的新密码不一致'))
        } else {
          callback()
        }
      },
      trigger: 'blur',
    },
  ],
}

async function submit(): Promise<void> {
  if (loading.value) return
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  loading.value = true
  try {
    await api.post('/auth/change-password', {
      old_password: form.old_password,
      new_password: form.new_password,
    })
    auth.markPasswordChanged()
    ElMessage.success('密码修改成功')
    await router.replace(auth.isAdmin ? '/admin' : '/')
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    loading.value = false
  }
}

async function logout(): Promise<void> {
  await auth.logout()
  await router.replace('/login')
}
</script>
