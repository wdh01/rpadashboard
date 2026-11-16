import axios, { type AxiosError } from 'axios'

import { getCookie, sanitizeBusinessText } from './utils'

let unauthorizedHandler: (() => void) | null = null

export function setUnauthorizedHandler(handler: () => void): void {
  unauthorizedHandler = handler
}

const api = axios.create({
  baseURL: '/api',
  withCredentials: true,
  timeout: 30000,
})

api.interceptors.request.use((config) => {
  const csrf = getCookie('rpa_csrf')
  if (csrf) {
    ;(config.headers as Record<string, string>)['X-CSRF-Token'] = csrf
  }
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    if (error.response?.status === 401) {
      unauthorizedHandler?.()
    }
    return Promise.reject(error)
  },
)

export function errorMessage(error: unknown): string {
  const axiosError = error as AxiosError<any>
  const data = axiosError.response?.data
  if (!data) {
    return axiosError.message || '网络请求失败，请检查服务是否正常'
  }
  const detail = data.detail ?? data.message ?? data
  if (typeof detail === 'string') {
    return detail
  }
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        const location = Array.isArray(item.loc) ? item.loc.slice(1).join('.') : ''
        return `${location ? `${location}: ` : ''}${item.msg || JSON.stringify(item)}`
      })
      .join('；')
  }
  if (detail && typeof detail === 'object') {
    if (detail.message) {
      return detail.message
    }
    return JSON.stringify(detail)
  }
  return String(detail)
}

/**
 * 业务端错误提示：不展示 Prefect / Worker / 工作池等实现细节。
 */
export function businessErrorMessage(error: unknown): string {
  const axiosError = error as AxiosError<any>
  const response = axiosError.response

  if (!response) {
    return '任务服务暂时不可用，请稍后重试或联系管理员'
  }

  const detail = response.data?.detail
  const code = detail && typeof detail === 'object' ? detail.code : ''

  if (code === 'already_running') {
    return '流程正在运行中，请等待结束或先停止'
  }
  if (code === 'not_cancellable') {
    return '当前任务已经结束，无法停止'
  }
  if (code === 'deployment_not_ready') {
    return '流程暂时不可用，请稍后重试或联系管理员'
  }
  if (code === 'worker_offline' || code === 'prefect_error') {
    return '任务服务暂时不可用，请稍后重试或联系管理员'
  }

  if (response.status === 401) {
    return '登录已失效，请重新登录'
  }
  if (response.status === 403) {
    const message = typeof detail === 'string' ? detail : ''
    if (message.includes('执行者')) {
      return message
    }
    return '当前操作没有权限，或页面已过期，请刷新后重试'
  }
  if (response.status === 404) {
    return '流程不存在或无权访问'
  }
  if (response.status >= 500) {
    return '任务服务暂时不可用，请稍后重试或联系管理员'
  }

  const message = sanitizeBusinessText(errorMessage(error))
  return message || '操作失败，请稍后重试'
}

export default api
