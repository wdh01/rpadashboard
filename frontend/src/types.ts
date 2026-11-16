export interface DepartmentInfo {
  id: number
  name: string
}

export interface UserInfo {
  id: number
  username: string
  display_name: string
  role: 'admin' | 'dept'
  is_active: boolean
  must_change_password: boolean
  department: DepartmentInfo | null
  last_login_at: string | null
}

export interface PublicConfig {
  portal_name: string
  announcement: string
  version: string
}

export interface RunInfo {
  id: string | null
  flow_id: string | null
  flow_name: string
  deployment_id: string | null
  prefect_flow_run_id: string | null
  prefect_run_name: string
  executor_id: number | null
  executor_name: string
  user_id?: number | null
  username?: string
  department_id?: number | null
  department_name?: string
  status: string
  state_type: string | null
  state_name: string | null
  state_message: string | null
  is_external: boolean
  is_active: boolean
  created_at: string | null
  submitted_at: string | null
  started_at: string | null
  ended_at: string | null
  duration_seconds: number | null
  cancel_requested_at: string | null
  cancel_requested_by: number | null
  last_synced_at: string | null
  prefect_url: string | null
}

export interface FlowSummary {
  id: string
  display_name: string
  description: string
  deployment_id: string
  deployment_name: string
  prefect_flow_name: string
  work_pool_name: string
  sort_order: number
  allow_concurrent: boolean
  deployment_status: string
  worker_online: boolean
  active_run: RunInfo | null
  can_run: boolean
  can_cancel: boolean
  doc_updated_at: string | null
}

export interface FlowListResponse {
  flows: FlowSummary[]
  prefect_ok: boolean
  prefect_error: string | null
}

export interface Executor {
  id: number
  name: string
  department_id: number
}

export interface Attachment {
  id: number
  original_name: string
  mime: string
  size: number
  created_at: string
  download_url: string
}

export interface DocData {
  flow_id: string
  doc_html: string
  updated_at: string | null
  attachments: Attachment[]
}

export interface CurrentState {
  active: RunInfo | null
  latest: RunInfo | null
  prefect_ok: boolean
  prefect_error: string | null
  worker_online: boolean
  deployment_status: string
  can_run: boolean
  can_cancel: boolean
  flow?: {
    id: string
    display_name: string
    allow_concurrent: boolean
  }
}

export interface AdminFlow {
  id: string
  display_name: string
  description: string
  deployment_id: string
  deployment_name: string
  prefect_flow_name: string
  work_pool_name: string
  sort_order: number
  is_enabled: boolean
  allow_concurrent: boolean
  permission_count: number
  attachment_count: number
  created_at: string
  updated_at: string
  deployment_status?: string
  doc_html?: string
}

export interface AdminFlowDetail {
  flow: AdminFlow
  deployment_status: string
  permissions: Array<{
    user_id: number
    username: string
    display_name: string
    department_id: number | null
    department_name: string
  }>
  versions: Array<{
    id: number
    version: number
    size: number
    created_by: string
    created_at: string
    doc_html: string
  }>
  attachments: Attachment[]
}

export interface Department {
  id: number
  name: string
  is_active: boolean
  user_count: number
  executor_count: number
  created_at: string
}

export interface AdminUser {
  id: number
  username: string
  display_name: string
  role: string
  is_active: boolean
  must_change_password: boolean
  department_id: number | null
  department_name: string
  flow_ids: string[]
  last_login_at: string | null
  created_at: string
}

export interface AdminExecutor {
  id: number
  department_id: number
  department_name: string
  name: string
  is_active: boolean
  sort_order: number
  created_at: string
}

export interface Deployment {
  id: string
  name: string
  flow_id: string
  flow_name: string
  work_pool_name: string
  work_queue_name: string
  paused: boolean
  status: string
  tags: string[]
  description: string
  created: string
  updated: string
  parameter_openapi_schema: Record<string, unknown>
  added: boolean
  added_flow_id: string | null
  added_display_name: string | null
}

export interface Paged<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface AuditLog {
  id: number
  user_id: number | null
  username: string
  action: string
  target_type: string | null
  target_id: string | null
  detail: string | null
  ip: string | null
  created_at: string
}

export interface SystemSettings {
  portal_name: string
  announcement: string
  run_retention_days: number
  allow_cancel_external: boolean
}

export interface SystemInfo {
  app_version: string
  prefect_url: string
  prefect_ui_url: string
  work_pool: string
  prefect_ok: boolean
  prefect_version: string
  prefect_error: string | null
  deployment_count: number
  worker_online: boolean
  database_url: string
  upload_dir: string
  run_retention_days_env: number
}
