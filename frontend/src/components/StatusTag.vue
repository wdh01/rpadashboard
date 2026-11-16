<template>
  <el-tag :type="meta.type" effect="light" round>{{ meta.label }}</el-tag>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import { deploymentMeta, statusMeta } from '@/utils'

const props = withDefaults(
  defineProps<{
    status?: string | null
    kind?: 'run' | 'deployment'
  }>(),
  { status: '', kind: 'run' },
)

const meta = computed(() =>
  props.kind === 'deployment' ? deploymentMeta(props.status) : statusMeta(props.status),
)
</script>
