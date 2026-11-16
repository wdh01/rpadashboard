export function getCookie(name: string): string {
  const prefix = `${name}=`
  for (const part of document.cookie.split(';')) {
    const item = part.trim()
    if (item.startsWith(prefix)) {
      return decodeURIComponent(item.slice(prefix.length))
    }
  }
  return ''
}

export function parseUtc(value: string | null | undefined): Date | null {
  if (!value) return null
  if (/[zZ]$|[+-]\d{2}:\d{2}$/.test(value)) {
    return new Date(value)
  }
  return new Date(`${value}Z`)
}

function pad(value: number): string {
  return value.toString().padStart(2, '0')
}

export function formatDateTime(value: string | null | undefined): string {
  const date = parseUtc(value)
  if (!date || Number.isNaN(date.getTime())) return '—'
  const local = new Date(date.getTime() + 8 * 3600 * 1000)
  return `${local.getUTCFullYear()}-${pad(local.getUTCMonth() + 1)}-${pad(local.getUTCDate())} ${pad(
    local.getUTCHours(),
  )}:${pad(local.getUTCMinutes())}:${pad(local.getUTCSeconds())}`
}

export function formatDate(value: string | null | undefined): string {
  const text = formatDateTime(value)
  return text === '—' ? text : text.slice(0, 10)
}

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return '—'
  const total = Math.max(0, Math.floor(seconds))
  if (total < 60) return `${total} 秒`
  if (total < 3600) {
    const minutes = Math.floor(total / 60)
    const rest = total % 60
    return rest ? `${minutes} 分 ${rest} 秒` : `${minutes} 分`
  }
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  return minutes ? `${hours} 小时 ${minutes} 分` : `${hours} 小时`
}

export function formatSize(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

export interface StatusMeta {
  label: string
  type: 'primary' | 'success' | 'warning' | 'info' | 'danger'
}

const STATUS_MAP: Record<string, StatusMeta> = {
  SUBMITTED: { label: '已提交', type: 'info' },
  PENDING: { label: '排队中', type: 'warning' },
  SCHEDULED: { label: '排队中', type: 'warning' },
  RUNNING: { label: '运行中', type: 'primary' },
  CANCELLING: { label: '取消中', type: 'warning' },
  COMPLETED: { label: '已完成', type: 'success' },
  FAILED: { label: '失败', type: 'danger' },
  CRASHED: { label: '异常终止', type: 'danger' },
  CANCELLED: { label: '已取消', type: 'info' },
  PAUSED: { label: '已暂停', type: 'info' },
}

export function statusMeta(status: string | null | undefined): StatusMeta {
  return STATUS_MAP[(status || '').toUpperCase()] || { label: status || '未知', type: 'info' }
}

const DEPLOYMENT_MAP: Record<string, StatusMeta> = {
  READY: { label: '正常', type: 'success' },
  PAUSED: { label: '已暂停', type: 'warning' },
  MISSING: { label: '未同步', type: 'danger' },
  UNKNOWN: { label: '未知', type: 'info' },
  NOT_READY: { label: '未就绪', type: 'warning' },
}

export function deploymentMeta(status: string | null | undefined): StatusMeta {
  return (
    DEPLOYMENT_MAP[(status || '').toUpperCase()] || {
      label: status || '未知',
      type: 'info',
    }
  )
}

/**
 * 业务端只展示业务语言，不暴露 Prefect / Worker / 工作池 / 部署等实现细节。
 */
export function sanitizeBusinessText(value: string | null | undefined): string {
  if (!value) return ''
  return value
    .replace(/Prefect/gi, '任务服务')
    .replace(/Worker/gi, '任务服务')
    .replace(/work[\s_-]?(pool|queue)/gi, '任务服务')
    .replace(/工作池|工作队列/g, '任务服务')
    .replace(/deployment/gi, '流程')
    .replace(/flow[\s_-]?run/gi, '流程')
    .replace(/部署/g, '流程')
    .replace(/\bAPI\b/gi, '服务')
    .replace(/接口/g, '服务')
}

export function uuid(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return crypto.randomUUID()
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}-${Math.random().toString(16).slice(2)}`
}

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    const element = document.createElement('textarea')
    element.value = text
    element.style.position = 'fixed'
    element.style.opacity = '0'
    document.body.appendChild(element)
    element.select()
    document.execCommand('copy')
    document.body.removeChild(element)
    return true
  }
}
