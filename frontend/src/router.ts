import { createRouter, createWebHistory } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/LoginView.vue'),
      meta: { public: true },
    },
    {
      path: '/change-password',
      name: 'change-password',
      component: () => import('@/views/ChangePasswordView.vue'),
      meta: { requiresAuth: true },
    },
    {
      path: '/',
      name: 'business',
      component: () => import('@/views/BusinessView.vue'),
      meta: { requiresAuth: true },
    },
    {
      path: '/task-data',
      name: 'task-data',
      component: () => import('@/views/TaskDataView.vue'),
      meta: { requiresAuth: true, title: '执行数据' },
    },
    {
      path: '/admin',
      component: () => import('@/views/admin/AdminLayout.vue'),
      meta: { requiresAuth: true, admin: true },
      children: [
        { path: '', redirect: '/admin/flows' },
        {
          path: 'flows',
          name: 'admin-flows',
          component: () => import('@/views/admin/FlowsView.vue'),
          meta: { title: '流程管理' },
        },
        {
          path: 'flows/:id',
          name: 'admin-flow-detail',
          component: () => import('@/views/admin/FlowDetailView.vue'),
          meta: { title: '流程详情' },
        },
        {
          path: 'accounts',
          name: 'admin-accounts',
          component: () => import('@/views/admin/AccountsView.vue'),
          meta: { title: '账号管理' },
        },
        {
          path: 'executors',
          name: 'admin-executors',
          component: () => import('@/views/admin/ExecutorsView.vue'),
          meta: { title: '执行者管理' },
        },
        {
          path: 'departments',
          name: 'admin-departments',
          component: () => import('@/views/admin/DepartmentsView.vue'),
          meta: { title: '部门管理' },
        },
        {
          path: 'runs',
          name: 'admin-runs',
          component: () => import('@/views/admin/RunsView.vue'),
          meta: { title: '运行记录' },
        },
        {
          path: 'task-data',
          name: 'admin-task-data',
          component: () => import('@/views/admin/AdminTaskDataView.vue'),
          meta: { title: '执行数据' },
        },
        {
          path: 'audit',
          name: 'admin-audit',
          component: () => import('@/views/admin/AuditView.vue'),
          meta: { title: '审计日志' },
        },
        {
          path: 'settings',
          name: 'admin-settings',
          component: () => import('@/views/admin/SettingsView.vue'),
          meta: { title: '系统设置' },
        },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (!auth.config.version) {
    await auth.fetchConfig()
  }
  if (!auth.loaded) {
    await auth.fetchMe()
  }

  if (to.meta.public) {
    if (auth.user) {
      return auth.isAdmin ? '/admin' : '/'
    }
    return true
  }

  if (to.meta.requiresAuth && !auth.user) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }

  if (auth.user?.must_change_password && to.path !== '/change-password') {
    return '/change-password'
  }

  if (auth.user && !auth.user.must_change_password && to.path === '/change-password') {
    return auth.isAdmin ? '/admin' : '/'
  }

  if (to.meta.admin && !auth.isAdmin) {
    return '/'
  }

  return true
})

router.afterEach((to) => {
  const auth = useAuthStore()
  const title = (to.meta.title as string | undefined) || ''
  const portal = auth.config.portal_name || 'RPA 流程中心'
  document.title = title ? `${title} - ${portal}` : portal
})

export default router
