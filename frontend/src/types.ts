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
  parameters: Record<string, unknown>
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
  has_business_user_id: boolean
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
  param_count: number
  run_tags: string[]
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
  business_user_id: string
  is_active: boolean
  sort_order: number
  created_at: string
}

export type FlowParamType = 'text' | 'textarea' | 'select' | 'number' | 'boolean' | 'date'

export type FlowParamSource =
  | 'input'
  | 'executor_user_id'
  | 'executor_name'
  | 'operator'
  | 'fixed'

export interface FlowParamOption {
  value: string
  label: string
}

export interface FlowParamDef {
  name: string
  label: string
  type: FlowParamType
  source: FlowParamSource
  required: boolean
  default: unknown
  placeholder: string
  help: string
  options: FlowParamOption[]
  max_length: number | null
  min: number | null
  max: number | null
  hidden: boolean
  order: number
}

export interface RunFormField {
  name: string
  label: string
  type: FlowParamType
  source: FlowParamSource
  required: boolean
  placeholder: string
  help: string
  options: FlowParamOption[]
  max_length: number | null
  min: number | null
  max: number | null
  value: unknown
  editable: boolean
}

export interface RunForm {
  flow_id: string
  executor: { id: number; name: string }
  fields: RunFormField[]
  configured: boolean
}

export interface FlowParametersResponse {
  defs: FlowParamDef[]
  tags: string[]
  deployment_schema: Record<string, unknown>
  schema_parameters: string[]
  suggested: FlowParamDef[]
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

export type TaskDataColumnType =
  | 'text'
  | 'number'
  | 'date'
  | 'datetime'
  | 'tag'
  | 'long_text'
  | 'boolean'

export type TaskDataFilterType = 'text' | 'select' | 'date_range' | 'number_range'

export type TaskDataTagType = 'primary' | 'success' | 'warning' | 'info' | 'danger'

export interface TaskDataValueMapItem {
  label: string
  type: TaskDataTagType
}

export interface TaskDataColumnConfig {
  column: string
  alias: string
  visible_list: boolean
  visible_detail: boolean
  order: number
  width: number | null
  align: 'left' | 'center' | 'right'
  type: TaskDataColumnType
  value_map: Record<string, TaskDataValueMapItem>
  empty_text: string
  searchable: boolean
  filterable: boolean
  filter_type: TaskDataFilterType | null
  sortable: boolean
  editable: boolean
}

export interface TaskDataMetaColumn {
  column: string
  alias: string
  type: TaskDataColumnType
  width: number | null
  align: 'left' | 'center' | 'right'
  value_map: Record<string, TaskDataValueMapItem>
  empty_text: string
  sortable: boolean
  editable: boolean
}

export interface TaskDataFilter {
  column: string
  alias: string
  filter_type: TaskDataFilterType
  options: Array<{ value: string; label: string }>
}

export interface TaskDataMeta {
  configured: boolean
  flow_id?: string
  flow_name?: string
  display_name?: string
  key_column?: string
  list_columns: TaskDataMetaColumn[]
  detail_columns: TaskDataMetaColumn[]
  edit_columns: TaskDataMetaColumn[]
  filters: TaskDataFilter[]
  search_enabled: boolean
  can_delete: boolean
  page_size: number
  default_order: { column: string; direction: 'asc' | 'desc' }
}

export interface TaskDataRow {
  __key?: string
  [key: string]: unknown
}

export interface TaskDataPage {
  items: TaskDataRow[]
  total: number
  page: number
  page_size: number
  queried_at: string
}

export interface TaskDataFlow {
  id: string
  display_name: string
  task_display_name: string
  updated_at: string | null
}

export interface AdminTaskSourceSummary {
  flow_id: string
  flow_name: string
  deployment_name: string
  is_enabled: boolean
  source: {
    display_name: string
    database_name: string
    table_name: string
    key_column: string
    column_count: number
    is_enabled: boolean
    updated_at: string | null
  } | null
}

export interface AdminTaskSourceDetail {
  flow: {
    id: string
    display_name: string
    deployment_name: string
  }
  source: {
    configured: boolean
    id?: number
    flow_id?: string
    display_name?: string
    database_name?: string
    table_name?: string
    key_column?: string
    default_order_column?: string | null
    default_order_direction?: 'asc' | 'desc'
    columns?: TaskDataColumnConfig[]
    page_size?: number
    is_enabled?: boolean
    updated_at?: string | null
  }
}

export interface TaskDbStatus {
  ok: boolean
  configured: boolean
  version?: string
  latency_ms?: number
  host?: string
  port?: number
  user?: string
  error?: string
}

export interface TaskDbTable {
  name: string
  comment: string
}

export interface TaskDbColumn {
  name: string
  data_type: string
  column_type: string
  is_nullable: boolean
  column_default: unknown
  character_maximum_length: number | null
  comment: string
  column_key: string
  extra: string
}

export interface TaskSourcePreviewResult {
  columns: Array<
    Pick<TaskDataMetaColumn, 'column' | 'alias' | 'type' | 'width' | 'align' | 'value_map' | 'empty_text'> & {
      source_column?: TaskDbColumn
    }
  >
  rows: TaskDataRow[]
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
