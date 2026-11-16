/// <reference types="vite/client" />

declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<object, object, unknown>
  export default component
}

declare module '@wangeditor/editor-for-vue' {
  export const Editor: any
  export const Toolbar: any
}
