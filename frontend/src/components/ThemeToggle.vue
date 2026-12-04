<template>
  <el-dropdown trigger="click" placement="bottom-end" popper-class="theme-menu" @command="setMode">
    <button
      type="button"
      class="theme-toggle"
      :title="`主题：${current.label}`"
      aria-label="切换主题"
    >
      <el-icon><component :is="current.icon" /></el-icon>
    </button>
    <template #dropdown>
      <el-dropdown-menu>
        <el-dropdown-item v-for="item in options" :key="item.value" :command="item.value">
          <el-icon><component :is="item.icon" /></el-icon>
          <span class="theme-menu-label">{{ item.label }}</span>
          <el-icon v-if="theme.mode === item.value" class="theme-menu-check">
            <Select />
          </el-icon>
        </el-dropdown-item>
      </el-dropdown-menu>
    </template>
  </el-dropdown>
</template>

<script setup lang="ts">
import { Monitor, Moon, Select, Sunny } from '@element-plus/icons-vue'
import { computed } from 'vue'

import { useThemeStore, type ThemeMode } from '@/stores/theme'

const theme = useThemeStore()

const options = [
  { value: 'light' as ThemeMode, label: '亮色', icon: Sunny },
  { value: 'dark' as ThemeMode, label: '暗色', icon: Moon },
  { value: 'system' as ThemeMode, label: '跟随系统', icon: Monitor },
]

const current = computed(
  () => options.find((item) => item.value === theme.mode) ?? options[2],
)

function setMode(mode: ThemeMode): void {
  theme.setMode(mode)
}
</script>
