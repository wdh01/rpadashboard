<template>
  <div class="editor-shell">
    <Toolbar
      class="editor-toolbar"
      :editor="editorRef"
      :default-config="toolbarConfig"
      mode="default"
    />
    <Editor
      v-model="valueHtml"
      class="editor-content"
      :style="{ height: `${height}px` }"
      :default-config="editorConfig"
      mode="default"
      @on-created="handleCreated"
    />
  </div>
</template>

<script setup lang="ts">
import '@wangeditor/editor/dist/css/style.css'

import { Editor, Toolbar } from '@wangeditor/editor-for-vue'
import { ElMessage } from 'element-plus'
import { onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'

import { getCookie } from '@/utils'

const props = withDefaults(
  defineProps<{
    modelValue: string
    flowId: string
    height?: number
  }>(),
  { height: 460 },
)

const emit = defineEmits<{
  (event: 'update:modelValue', value: string): void
}>()

const editorRef = shallowRef<any>()
const valueHtml = ref(props.modelValue || '')

watch(
  () => props.modelValue,
  (value) => {
    if ((value || '') !== valueHtml.value) {
      valueHtml.value = value || ''
    }
  },
)

watch(valueHtml, (value) => {
  emit('update:modelValue', value)
})

const toolbarConfig = {
  excludeKeys: ['group-video', 'fullScreen', 'insertVideo', 'uploadVideo'],
}

const editorConfig = reactive<any>({
  placeholder: '请输入流程使用说明，可粘贴或上传图片……',
  MENU_CONF: {
    uploadImage: {
      server: `/api/admin/flows/${props.flowId}/images`,
      fieldName: 'file',
      maxFileSize: 5 * 1024 * 1024,
      allowedFileTypes: ['image/png', 'image/jpeg', 'image/gif', 'image/webp'],
      headers: {
        'X-CSRF-Token': getCookie('rpa_csrf'),
      },
      withCredentials: true,
      timeout: 30 * 1000,
      customInsert(res: any, insertFn: (url: string, alt: string, href: string) => void) {
        if (res?.url) {
          insertFn(res.url, res.original_name || '图片', res.url)
        } else {
          ElMessage.error('图片上传返回格式不正确')
        }
      },
      onError(_file: File, error: Error) {
        ElMessage.error(`图片上传失败：${error.message}`)
      },
    },
  },
})

watch(
  () => props.flowId,
  (flowId) => {
    editorConfig.MENU_CONF.uploadImage.server = `/api/admin/flows/${flowId}/images`
    editorConfig.MENU_CONF.uploadImage.headers['X-CSRF-Token'] = getCookie('rpa_csrf')
  },
)

function handleCreated(editor: any): void {
  editorRef.value = editor
}

onBeforeUnmount(() => {
  editorRef.value?.destroy?.()
})
</script>
