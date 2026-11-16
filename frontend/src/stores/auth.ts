import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import api from '@/api'
import type { PublicConfig, UserInfo } from '@/types'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<UserInfo | null>(null)
  const config = ref<PublicConfig>({
    portal_name: 'RPA 流程中心',
    announcement: '',
    version: '',
  })
  const loaded = ref(false)

  const isAdmin = computed(() => user.value?.role === 'admin')
  const displayName = computed(() => user.value?.display_name || user.value?.username || '')
  const departmentName = computed(() => user.value?.department?.name || '')

  async function fetchConfig(): Promise<void> {
    try {
      const { data } = await api.get<PublicConfig>('/public/config')
      config.value = data
      document.title = data.portal_name || 'RPA 流程中心'
    } catch {
      // 登录页也允许在后端暂时不可用时展示默认标题
    }
  }

  async function fetchMe(): Promise<void> {
    try {
      const { data } = await api.get<{ user: UserInfo }>('/auth/me')
      user.value = data.user
    } catch {
      user.value = null
    } finally {
      loaded.value = true
    }
  }

  async function login(username: string, password: string): Promise<UserInfo> {
    const { data } = await api.post<{ user: UserInfo }>('/auth/login', { username, password })
    user.value = data.user
    return data.user
  }

  async function logout(): Promise<void> {
    try {
      await api.post('/auth/logout')
    } finally {
      user.value = null
    }
  }

  function clear(): void {
    user.value = null
    loaded.value = true
  }

  function markPasswordChanged(): void {
    if (user.value) {
      user.value.must_change_password = false
    }
  }

  return {
    user,
    config,
    loaded,
    isAdmin,
    displayName,
    departmentName,
    fetchConfig,
    fetchMe,
    login,
    logout,
    clear,
    markPasswordChanged,
  }
})
