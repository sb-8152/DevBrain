import type { CSSProperties, ReactNode } from 'react'
import { Card, Empty, Space, Tag, Tooltip, Typography } from 'antd'
import {
  ClockCircleOutlined,
  DeploymentUnitOutlined,
  FileTextOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeSanitize from 'rehype-sanitize'
import type { SimilarRequirement, StageRunDetail, StageRunSummary, TokenUsage } from '../types'
import {
  formatDateTime,
  formatDuration,
  formatSimilarity,
  formatTokens,
  renderRuntimeModel,
  statusColor,
  statusLabel,
  tokenSourceLabel,
} from '../utils'

export function PageHeader({
  title,
  subtitle,
  tags,
  extra,
}: {
  title: ReactNode
  subtitle?: ReactNode
  tags?: ReactNode
  extra?: ReactNode
}) {
  return (
    <div className="page-header">
      <div className="page-header-main">
        <div className="page-title-row">
          <h1 className="page-title">{title}</h1>
          {tags}
        </div>
        {subtitle ? <div className="page-subtitle">{subtitle}</div> : null}
      </div>
      {extra ? <div className="page-header-extra">{extra}</div> : null}
    </div>
  )
}

export function StatusTag({
  status,
  text,
  icon,
}: {
  status: string | null | undefined
  text?: string
  icon?: ReactNode
}) {
  return (
    <Tag color={statusColor(status)} icon={icon} className="status-tag">
      {text ?? statusLabel(status)}
    </Tag>
  )
}

export function SpaceTag({ space }: { space: string | null | undefined }) {
  const isRD = space === 'RD'
  return (
    <Tag
      color={isRD ? 'geekblue' : 'magenta'}
      icon={isRD ? <DeploymentUnitOutlined /> : <FileTextOutlined />}
      className="status-tag"
    >
      {isRD ? '研发空间' : '交付空间'}
    </Tag>
  )
}

export function tokenSourceColor(source: string | null | undefined): string {
  if (source === 'api') return 'green'
  if (source === 'estimated') return 'gold'
  if (source === 'unavailable') return 'default'
  return 'default'
}

export function DurationText({
  ms,
  className,
}: {
  ms: number | null | undefined
  className?: string
}) {
  return (
    <Tooltip title={ms === null || ms === undefined ? '未记录' : `${ms} ms`}>
      <span className={className}>
        <ClockCircleOutlined /> {formatDuration(ms)}
      </span>
    </Tooltip>
  )
}

export function RunMetrics({
  run,
  showRuntime = true,
}: {
  run: StageRunSummary | StageRunDetail
  showRuntime?: boolean
}) {
  return (
    <Space size={[10, 6]} wrap className="run-metrics">
      {showRuntime ? (
        <Tooltip title="本次执行的 Runtime / Model">
          <span className="metric-inline">
            <ThunderboltOutlined /> {renderRuntimeModel(run.runtime_key, run.model_key)}
          </span>
        </Tooltip>
      ) : null}
      <Tooltip
        title={`输入 ${formatTokens(run.prompt_tokens)} / 输出 ${formatTokens(
          run.completion_tokens,
        )} / 推理 ${formatTokens(run.reasoning_tokens)}（推理包含在输出中）`}
      >
        <span className="metric-inline">
          <span className="metric-label">Tokens</span> {formatTokens(run.total_tokens)}
          <Tag color={tokenSourceColor(run.token_source)} className="metric-source-tag">
            {tokenSourceLabel(run.token_source)}
          </Tag>
        </span>
      </Tooltip>
      <span className="metric-inline">
        <ClockCircleOutlined /> {formatDuration(run.duration_ms)}
      </span>
      {run.triggered_by ? (
        <span className="metric-inline muted">执行人：{run.triggered_by.display_name}</span>
      ) : null}
    </Space>
  )
}

export function TokenBreakdown({ run }: { run: TokenUsage & { token_source: string } }) {
  return (
    <div className="token-breakdown">
      <div className="token-cell">
        <span>输入</span>
        <strong>{formatTokens(run.prompt_tokens)}</strong>
      </div>
      <div className="token-cell">
        <span>输出</span>
        <strong>{formatTokens(run.completion_tokens)}</strong>
      </div>
      <div className="token-cell">
        <span>其中推理</span>
        <strong>{formatTokens(run.reasoning_tokens)}</strong>
      </div>
      <div className="token-cell">
        <span>合计</span>
        <strong>{formatTokens(run.total_tokens)}</strong>
      </div>
      <div className="token-cell">
        <span>来源</span>
        <strong>{tokenSourceLabel(run.token_source)}</strong>
      </div>
    </div>
  )
}

export function MarkdownView({ content, className }: { content: string; className?: string }) {
  if (!content || !content.trim()) {
    return <span className="muted">暂无内容</span>
  }
  return (
    <div className={`markdown-body ${className ?? ''}`.trim()}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeSanitize]}>
        {content}
      </ReactMarkdown>
    </div>
  )
}

export function JsonView({
  value,
  maxHeight,
  className,
}: {
  value: unknown
  maxHeight?: number
  className?: string
}) {
  const text =
    typeof value === 'string' ? value : (JSON.stringify(value, null, 2) ?? 'null')
  const style: CSSProperties = maxHeight ? { maxHeight } : {}
  return (
    <pre className={`prompt-box ${className ?? ''}`.trim()} style={style}>
      {text}
    </pre>
  )
}

export function SimilarRequirements({
  items,
  emptyText = '暂无相似需求',
}: {
  items: SimilarRequirement[]
  emptyText?: string
}) {
  if (!items.length) {
    return <span className="muted">{emptyText}</span>
  }
  return (
    <div className="similar-list">
      {items.map((item) => (
        <div className="similar-item" key={`${item.feature_code}-${item.title}`}>
          <div className="similar-item-head">
            <Space size={8} wrap>
              <Tag color="blue">{item.feature_code}</Tag>
              <span className="similar-title">{item.title}</span>
            </Space>
            <Tag color="purple">{formatSimilarity(item.similarity)}</Tag>
          </div>
          <div className="similar-snippet">{item.snippet}</div>
        </div>
      ))}
    </div>
  )
}

export function Panel({
  title,
  extra,
  children,
  className,
}: {
  title?: ReactNode
  extra?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <Card className={`panel-card ${className ?? ''}`.trim()} title={title} extra={extra}>
      {children}
    </Card>
  )
}

export function EmptyBlock({
  description,
  action,
}: {
  description: ReactNode
  action?: ReactNode
}) {
  return (
    <Empty
      image={Empty.PRESENTED_IMAGE_SIMPLE}
      description={<span className="muted">{description}</span>}
    >
      {action}
    </Empty>
  )
}

export function TimeText({ value }: { value: string | null | undefined }) {
  return <Typography.Text className="muted">{formatDateTime(value)}</Typography.Text>
}
