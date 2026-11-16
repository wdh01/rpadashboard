<template>
  <div>
    <div v-if="docHtml" class="doc-content" v-html="docHtml"></div>
    <el-empty v-else description="管理员暂未上传使用说明" :image-size="90" />

    <div v-if="attachments.length" class="attachments">
      <div class="attachments-title">附件下载</div>
      <div class="attachment-list">
        <a
          v-for="item in attachments"
          :key="item.id"
          class="attachment-item"
          :href="item.download_url"
          target="_blank"
          rel="noopener"
        >
          <span class="attachment-name">{{ item.original_name }}</span>
          <span class="attachment-size">{{ formatSize(item.size) }}</span>
        </a>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { Attachment } from '@/types'
import { formatSize } from '@/utils'

defineProps<{
  docHtml: string
  attachments: Attachment[]
}>()
</script>
