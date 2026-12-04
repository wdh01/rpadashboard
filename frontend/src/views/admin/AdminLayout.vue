<template>
  <div class="admin-layout">
    <aside class="admin-aside">
      <div class="admin-brand">
        <div class="brand-mark">
          <el-icon><Monitor /></el-icon>
        </div>
        <span>{{ auth.config.portal_name }}</span>
      </div>
      <el-menu class="admin-menu" :default-active="activeMenu" router>
        <el-menu-item v-for="item in menuItems" :key="item.path" :index="item.path">
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
        </el-menu-item>
      </el-menu>
      <div class="admin-aside-footer">管理端 · v{{ auth.config.version || '1.0.0' }}</div>
    </aside>

    <div class="admin-main">
      <header class="admin-header">
        <div class="admin-header-left">
          <el-button
            class="mobile-menu-button"
            text
            circle
            @click="drawerVisible = true"
          >
            <el-icon><Menu /></el-icon>
          </el-button>
          <span class="admin-header-title">{{ pageTitle }}</span>
        </div>
        <div class="admin-header-right">
          <ThemeToggle />
          <el-button text @click="router.push('/')">业务端</el-button>
          <span>{{ auth.displayName }}</span>
          <el-button text @click="router.push('/change-password')">修改密码</el-button>
          <el-button text @click="logout">退出</el-button>
        </div>
      </header>
      <main class="admin-content">
        <router-view />
      </main>
    </div>

    <el-drawer v-model="drawerVisible" direction="ltr" size="250px" :with-header="false">
      <div class="admin-drawer-body">
        <div class="admin-brand" style="margin: 0 0 12px; padding: 0 0 16px; border-bottom: 1px solid #1e3a6e">
          <div class="brand-mark">
            <el-icon><Monitor /></el-icon>
          </div>
          <span>{{ auth.config.portal_name }}</span>
        </div>
        <el-menu
          class="admin-menu"
          :default-active="activeMenu"
          router
          @select="drawerVisible = false"
        >
          <el-menu-item v-for="item in menuItems" :key="item.path" :index="item.path">
            <el-icon><component :is="item.icon" /></el-icon>
            <span>{{ item.label }}</span>
          </el-menu-item>
        </el-menu>
      </div>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import {
  Avatar,
  Coin,
  Document,
  Grid,
  List,
  Menu,
  Monitor,
  OfficeBuilding,
  Setting,
  User,
} from '@element-plus/icons-vue'
import { ElMessageBox } from 'element-plus'
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import ThemeToggle from '@/components/ThemeToggle.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const drawerVisible = ref(false)

const menuItems = [
  { path: '/admin/flows', label: '流程管理', icon: Grid },
  { path: '/admin/accounts', label: '账号管理', icon: User },
  { path: '/admin/executors', label: '执行者管理', icon: Avatar },
  { path: '/admin/departments', label: '部门管理', icon: OfficeBuilding },
  { path: '/admin/runs', label: '运行记录', icon: List },
  { path: '/admin/task-data', label: '执行数据', icon: Coin },
  { path: '/admin/audit', label: '审计日志', icon: Document },
  { path: '/admin/settings', label: '系统设置', icon: Setting },
]

const activeMenu = computed(() => {
  if (route.path.startsWith('/admin/flows')) return '/admin/flows'
  return route.path
})

const pageTitle = computed(() => {
  if (route.path.startsWith('/admin/flows/')) return '流程详情'
  return (route.meta.title as string) || '管理端'
})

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
</script>
