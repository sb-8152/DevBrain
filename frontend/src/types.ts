export interface Actor {
  name: string
  display_name: string
}

export interface User extends Actor {
  id: number
  role: string
  space_id: number
  space_kind: string
  space_name: string
  region_id: number
  region_name: string
}

export interface ApprovalOption {
  id: string
  title: string
  tradeoffs: string
  recommended: boolean
}

export interface ApprovalBrief {
  id: number
  status: string
  selected_option: string | null
  comment: string | null
}

export interface Approval extends ApprovalBrief {
  options: ApprovalOption[]
  approver?: Actor | null
  decided_at?: string | null
  created_at?: string | null
}

export interface SimilarRequirement {
  feature_code: string
  title: string
  similarity: number
  snippet: string
  feature_id?: number | null
  status?: string | null
}

export type ProductReferenceType = 'APPLICATION' | 'PROJECT' | 'EXTENSION_POINT'

export interface ProductReferenceInput {
  ref_type: ProductReferenceType
  ref_id: number
}

export interface FeatureProductReference extends ProductReferenceInput {
  id: number
  label: string
  parent_label: string
}

export interface ProductReferenceOptions {
  applications: { id: number; name: string; type: string }[]
  projects: {
    id: number
    name: string
    application_id: number
    application_name: string
    application_type: string
  }[]
  extension_points: {
    id: number
    key: string
    application_id: number
    application_name: string
    application_type: string
  }[]
}

export interface FeatureBrief {
  id: number
  code: string
  title: string
  status: string
}

export interface InstanceBrief {
  id: number
  status: string
  current_stage: string | null
  current_stage_title: string | null
  handed_to_rd: boolean
  runtime_key: string
  model_key: string | null
  created_at: string
  updated_at: string
}

export interface RequiredConfig {
  key: string
  type?: string
  required?: boolean
  description?: string
  owner?: string
}

export interface WritebackPreview {
  duration_ms: number
  token_total: number
  required_config_count: number
  updated_at: string | null
}

export interface Writeback {
  feature_id: number
  process_md: string
  changes_md: string
  duration_ms: number
  token_total: number
  required_config: RequiredConfig[]
  updated_at: string | null
}

export interface Feature {
  id: number
  code: string
  title: string
  description: string
  status: string
  region_id: number
  created_by?: Actor | null
  created_at: string
  updated_at: string
  similar_requirements: SimilarRequirement[]
  product_refs: FeatureProductReference[]
  instance: InstanceBrief | null
  writeback: Writeback | WritebackPreview | null
}

export interface TokenUsage {
  prompt_tokens: number
  completion_tokens: number
  reasoning_tokens: number
  total_tokens: number
}

export interface InstanceTotals extends TokenUsage {
  duration_ms: number
  runs: number
}

export interface StageRunSummary {
  id: number
  instance_id: number
  stage: string
  stage_title: string
  run_no: number
  status: string
  triggered_by?: Actor | null
  runtime_key: string
  model_key: string | null
  started_at: string | null
  finished_at: string | null
  duration_ms: number | null
  prompt_tokens: number
  completion_tokens: number
  reasoning_tokens: number
  total_tokens: number
  token_source: string
  stale_reason: string | null
  error: string | null
  preferred_option_id?: string | null
  approval: ApprovalBrief | null
}

export interface TraceEvent {
  id: number
  seq: number
  type: string
  payload: Record<string, unknown>
  duration_ms?: number | null
  created_at?: string | null
}

export interface Artifact {
  id: number
  kind: string
  title: string
  project_id?: number | null
  content_md: string
  data: Record<string, any>
  created_at?: string | null
}

export interface StageRunDetail extends Omit<StageRunSummary, 'approval'> {
  feedback: string | null
  external_run_id: string | null
  stage_owner_space: string | null
  can_confirm: boolean
  approval: Approval | null
  artifacts: Artifact[]
  trace_events: TraceEvent[]
  trace_redacted: boolean
  trace_notice?: string
}

export interface StageView {
  stage: string
  title: string
  description: string
  order: number
  owner_space: string
  owner_space_name: string
  state: string
  is_current: boolean
  latest_run: StageRunSummary | null
  runs: StageRunSummary[]
  can_run: boolean
  can_confirm: boolean
  run_block_reason: string | null
}

export interface InstanceSummary {
  id: number
  region_id: number
  status: string
  current_stage: string | null
  current_stage_title: string | null
  handed_to_rd: boolean
  runtime_key: string
  model_key: string | null
  created_at: string
  updated_at: string
  feature: FeatureBrief
  totals: InstanceTotals
  visible_stages: string[]
  branch_count?: number
  deployment_count?: number
}

export interface BranchInfo {
  id: number
  instance_id: number
  project_id: number
  project_name: string
  application_type: string | null
  name: string
  base_branch: string
  base_commit: string | null
  head_commit: string | null
  remote: string
  pushed_at: string | null
  created_at: string
  updated_at: string
}

export interface DeploymentInfo {
  id: number
  instance_id: number
  stage_run_id: number
  project_id: number | null
  project_name: string | null
  environment: string
  status: string
  url: string
  logs: string
  duration_ms: number | null
  simulated: boolean
  created_at: string
}

export interface InstanceDetail extends Omit<InstanceSummary, 'feature'> {
  feature: Feature
  stages: StageView[]
  writeback: Writeback | null
  branches?: BranchInfo[]
  deployments?: DeploymentInfo[]
}

export interface ProjectInfo {
  id: number
  name: string
  description: string
  language: string
  test_command: string
  default_branch: string
}

export interface ApplicationInfo {
  id: number
  name: string
  type: string
  description: string
  sort_order: number
  depends_on: {
    id: number
    application_id: number
    application_name: string
    kind: string
  }[]
  extension_points: { id: number; key: string; description: string }[]
  projects: ProjectInfo[]
}

export interface ApplicationPayload {
  name: string
  type: string
  description?: string
  sort_order?: number
}

export interface ProjectPayload {
  application_id?: number
  name?: string
  description?: string
  language?: string
  test_command?: string
  default_branch?: string
}

export interface ExtensionPointPayload {
  application_id?: number
  key?: string
  description?: string
}

export interface DependencyPayload {
  source_application_id: number
  target_application_id: number
  kind?: string
}

export interface KnowledgeEntryPayload {
  title?: string
  content?: string
  kind?: string
}

export interface ProductTree {
  region: { id: number; code: string; name: string } | null
  applications: ApplicationInfo[]
}

export interface KnowledgeEntry {
  id: number
  kind: string
  title: string
  content: string
  snippet: string
  source_type: string
  source_id: string
  project_id: number | null
  region_id: number
  extra: Record<string, any>
  created_at: string
  score?: number
}

export interface RuntimeProfile {
  key: string
  label: string
  type: string
  description: string
  available: boolean
  unavailable_reason: string
  supported_models: string[]
  manages_model: boolean
  capabilities: Record<string, any>
}

export interface ModelProfile {
  key: string
  label: string
  provider: string
  model: string
  base_url: string
  configured: boolean
  available: boolean
  unavailable_reason: string
  capabilities: Record<string, any>
}

export interface RuntimeSettings {
  runtime_key: string
  model_key: string | null
  runtimes: RuntimeProfile[]
  models: ModelProfile[]
}

export interface PendingConfirmation {
  run_id: number
  instance_id: number
  feature_code: string
  feature_title: string
  stage: string
  stage_title: string
  run_no: number
  started_at: string | null
}

export interface DashboardData {
  region_id: number
  instances_total: number
  instances_completed: number
  features_total: number
  features_archived: number
  awaiting_confirmation: number
  pending_confirmations: PendingConfirmation[]
  visible_stage_totals: InstanceTotals
  recent_instances: InstanceSummary[]
  knowledge_total: number | null
}

export interface StageRunRequest {
  runtime_key?: string | null
  model_key?: string | null
  content?: string | null
  feedback?: string | null
  preferred_option_id?: string | null
}

export interface ConfirmRequest {
  selected_option?: string | null
  comment?: string | null
}

export interface ConfirmResponse {
  run: StageRunDetail
  new_run: StageRunDetail | null
  rerun_error: string | null
}

export interface FeatureCreateRequest {
  title: string
  description?: string
  code?: string
  product_refs?: ProductReferenceInput[]
}

export interface FeaturePatchRequest {
  title?: string
  description?: string
  product_refs?: ProductReferenceInput[]
}

export interface InstanceSettingsRequest {
  runtime_key?: string | null
  model_key?: string | null
}

export interface RuntimeModelRequest {
  runtime_key: string
  model_key?: string | null
}
