import dayjs from 'dayjs'
import type {
  Feature,
  RequiredConfig,
  RuntimeSettings,
  StageView,
  Writeback,
  WritebackPreview,
} from './types'

export const STAGE_FALLBACK_LABELS: Record<string, string> = {
  REQUIREMENT_DESCRIPTION: '需求描述',
  REQUIREMENT_EXTRACTION: '需求提取',
  SOLUTION_DESIGN: '方案设计',
  CODE_DEVELOPMENT: '代码研发',
  CODE_REVIEW: '代码审查',
  TEST_PLAN: '测试方案',
  DEPLOYMENT_VERIFICATION: '部署验证',
}

const STATUS_LABELS: Record<string, string> = {
  RUNNING: '运行中',
  AWAITING_CONFIRMATION: '待确认',
  CONFIRMED: '已确认',
  REJECTED: '已驳回',
  FAILED: '失败',
  STALE: '已过期',
  NOT_STARTED: '未开始',
  COMPLETED: '已完成',
  ACTIVE: '进行中',
  WAITING_CONFIRMATION: '待确认',
  OPEN: '待处理',
  IN_PROGRESS: '进行中',
  DONE: '已完成',
  ARCHIVED: '已归档',
  PENDING: '待处理',
  APPROVED: '已通过',
  PASS: '通过',
  WARN: '关注',
  FAIL: '未通过',
  SKIPPED: '不适用',
  SUCCEEDED: '成功',
  PASSED: '通过',
  DELIVERY: '交付空间',
  RD: '研发空间',
}

const STATUS_COLORS: Record<string, string> = {
  RUNNING: 'blue',
  AWAITING_CONFIRMATION: 'gold',
  CONFIRMED: 'green',
  REJECTED: 'red',
  FAILED: 'red',
  STALE: 'default',
  NOT_STARTED: 'default',
  COMPLETED: 'green',
  ACTIVE: 'blue',
  WAITING_CONFIRMATION: 'gold',
  OPEN: 'blue',
  IN_PROGRESS: 'blue',
  DONE: 'green',
  ARCHIVED: 'default',
  PENDING: 'gold',
  APPROVED: 'green',
  PASS: 'green',
  WARN: 'gold',
  FAIL: 'red',
  SKIPPED: 'default',
  SUCCEEDED: 'green',
  PASSED: 'green',
  DELIVERY: 'magenta',
  RD: 'geekblue',
}

export function statusLabel(status: string | null | undefined): string {
  if (!status) return '—'
  return STATUS_LABELS[status] ?? status
}

export function statusColor(status: string | null | undefined): string {
  if (!status) return 'default'
  return STATUS_COLORS[status] ?? 'default'
}

export function stageLabel(stage: string | null | undefined): string {
  if (!stage) return '—'
  return STAGE_FALLBACK_LABELS[stage] ?? stage
}

export const REVIEW_AGENT_LABELS: Record<string, string> = {
  logic: 'Reviewer（逻辑）',
  security: 'Security（安全）',
  style: 'Style（规范）',
  supervisor: 'Supervisor',
}

export function reviewAgentLabel(agent: string | null | undefined): string {
  if (!agent) return '—'
  return REVIEW_AGENT_LABELS[agent] ?? agent
}

export const PRODUCT_REFERENCE_TYPE_LABELS: Record<string, string> = {
  APPLICATION: '应用',
  PROJECT: '工程',
  EXTENSION_POINT: '扩展点',
}

export function productReferenceTypeLabel(refType: string | null | undefined): string {
  if (!refType) return '引用'
  return PRODUCT_REFERENCE_TYPE_LABELS[refType] ?? refType
}

export function applicationTypeLabel(type: string | null | undefined): string {
  return { PLATFORM: '平台应用', BUSINESS: '业务应用', CUSTOM: '定制应用' }[type ?? ''] ?? type ?? '—'
}

export function functionTypeLabel(type: string | null | undefined): string {
  return { BUSINESS: '业务功能', PLATFORM: '平台功能' }[type ?? ''] ?? type ?? '—'
}

export function deliveryTypeLabel(type: string | null | undefined): string {
  return { CUSTOM: '定制应用', PLATFORM: '平台应用' }[type ?? ''] ?? type ?? '—'
}

export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return '—'
  if (ms < 1000) return `${Math.round(ms)} ms`
  if (ms < 60_000) return `${Number((ms / 1000).toFixed(1))}s`
  const totalSeconds = Math.floor(ms / 1000)
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60
  return `${minutes}m${String(seconds).padStart(2, '0')}s`
}

export function formatTokens(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return value.toLocaleString('en-US')
}

export function tokenSourceLabel(source: string | null | undefined): string {
  switch (source) {
    case 'api':
      return 'API 实际用量'
    case 'estimated':
      return '估算（stub）'
    case 'unavailable':
      return '不可用'
    case 'not_applicable':
      return '不调用模型'
    default:
      return source ?? '—'
  }
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  const parsed = dayjs(value)
  return parsed.isValid() ? parsed.format('YYYY-MM-DD HH:mm:ss') : value
}

export function formatSimilarity(value: number): string {
  return `${Math.round(value * 100)}%`
}

export function shortenCommit(value: string | null | undefined, length = 10): string {
  if (!value) return '—'
  return value.length > length ? `${value.slice(0, length)}…` : value
}

export function knowledgeKindLabel(kind: string): string {
  const labels: Record<string, string> = {
    REQUIREMENT_FEATURE: '需求功能',
    BUSINESS_DOC: '业务文档',
    MANUAL: '手工知识',
    CODE: '代码',
    REQUIREMENT_DESCRIPTION: '需求描述',
    REQUIREMENT_EXTRACTION: '需求提取',
    SOLUTION_DESIGN: '方案设计',
    CODE_DEVELOPMENT: '代码研发',
    CODE_REVIEW: '代码审查',
    TEST_PLAN: '测试方案',
    DEPLOYMENT_VERIFICATION: '部署验证',
  }
  return labels[kind] ?? kind
}

export function isFullWriteback(
  writeback: Feature['writeback'] | Writeback | WritebackPreview | null | undefined,
): writeback is Writeback {
  return !!writeback && 'process_md' in writeback
}

export function findArtifact<T extends { kind: string }>(artifacts: T[], kind: string): T | undefined {
  return artifacts.find((artifact) => artifact.kind === kind)
}

export function defaultStageFor(stages: StageView[]): StageView | null {
  if (!stages.length) return null
  return (
    stages.find((stage) => stage.is_current) ??
    stages.find((stage) => stage.state === 'AWAITING_CONFIRMATION') ??
    [...stages].reverse().find((stage) => stage.runs.length > 0) ??
    stages[0]
  )
}

export function nextStageFor(stages: StageView[], stageValue: string): StageView | null {
  const index = stages.findIndex((stage) => stage.stage === stageValue)
  if (index === -1) return null
  return stages[index + 1] ?? null
}

export function renderRuntimeModel(runtimeKey: string | null | undefined, modelKey: string | null | undefined): string {
  if (!runtimeKey) return '—'
  if (runtimeKey === 'native') return `${runtimeKey} · ${modelKey ?? '未指定模型'}`
  if (runtimeKey === 'stub') return 'stub（离线演示）'
  return `${runtimeKey} · 模型由 Runtime 管理`
}

export function verdictSeverity(severity: string): 'error' | 'warning' | 'info' {
  if (severity === 'error') return 'error'
  if (severity === 'warning') return 'warning'
  return 'info'
}

export function isRuntimeChoiceValid(
  settings: RuntimeSettings | undefined,
  runtimeKey: string,
  modelKey: string | null,
): boolean {
  if (!settings) return false
  const runtime = settings.runtimes.find((item) => item.key === runtimeKey)
  if (!runtime || !runtime.available) return false
  if (runtimeKey === 'native') {
    if (!modelKey) return false
    const model = settings.models.find((item) => item.key === modelKey)
    return !!model?.available && runtime.supported_models.includes(modelKey)
  }
  return true
}

export function requiredConfigs(value: RequiredConfig[] | null | undefined): RequiredConfig[] {
  return value ?? []
}
