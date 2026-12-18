import { Alert, Collapse, Drawer, Empty, Space, Tag } from 'antd'
import type { CollapseProps } from 'antd'
import type { StageRunDetail, TraceEvent } from '../types'
import {
  formatDateTime,
  formatDuration,
  reviewAgentLabel,
  tokenSourceLabel,
} from '../utils'
import { JsonView, RunMetrics, StatusTag, TokenBreakdown } from './ui'

const EVENT_LABELS: Record<string, string> = {
  SYSTEM_PROMPT: '系统提示词',
  USER_PROMPT: '用户提示词',
  REASONING: '思考过程',
  LLM_RESPONSE: '模型响应',
  TOOL_CALL: '工具调用',
  TOOL_RESULT: '工具结果',
  ARTIFACT: '阶段产物',
  CONFIRMATION: '人工确认',
  ERROR: '错误',
}

const EVENT_COLORS: Record<string, string> = {
  SYSTEM_PROMPT: 'purple',
  USER_PROMPT: 'blue',
  REASONING: 'gold',
  LLM_RESPONSE: 'green',
  TOOL_CALL: 'cyan',
  TOOL_RESULT: 'cyan',
  ARTIFACT: 'geekblue',
  CONFIRMATION: 'magenta',
  ERROR: 'red',
}

function asText(value: unknown): string {
  if (typeof value === 'string') return value
  if (value === null || value === undefined) return ''
  try {
    return JSON.stringify(value, null, 2)
  } catch {
    return String(value)
  }
}

function eventBody(event: TraceEvent) {
  const payload = event.payload ?? {}
  if (event.type === 'SYSTEM_PROMPT' || event.type === 'USER_PROMPT' || event.type === 'REASONING') {
    return (
      <>
        <div className="trace-meta">
          {typeof payload.attempt === 'number' ? <Tag>第 {payload.attempt} 次尝试</Tag> : null}
          {typeof payload.runtime === 'string' ? <Tag color="geekblue">{payload.runtime}</Tag> : null}
          {typeof payload.model === 'string' ? <Tag>{payload.model}</Tag> : null}
        </div>
        <pre className="prompt-box">{asText(payload.text)}</pre>
      </>
    )
  }
  if (event.type === 'LLM_RESPONSE') {
    const usage = payload.usage as Record<string, unknown> | undefined
    return (
      <>
        <div className="trace-meta">
          {payload.stub ? <Tag color="gold">离线 stub</Tag> : null}
          {typeof payload.model === 'string' ? <Tag>{payload.model}</Tag> : null}
          {typeof payload.runtime === 'string' ? <Tag color="geekblue">{payload.runtime}</Tag> : null}
          {typeof payload.attempt === 'number' ? <Tag>第 {payload.attempt} 次尝试</Tag> : null}
          {usage ? (
            <Tag>
              输入 {String(usage.prompt_tokens ?? 0)} / 输出 {String(usage.completion_tokens ?? 0)}
            </Tag>
          ) : null}
        </div>
        <pre className="prompt-box">{asText(payload.text)}</pre>
        {payload.metadata ? <JsonView value={payload.metadata} maxHeight={180} /> : null}
      </>
    )
  }
  if (event.type === 'TOOL_CALL') {
    return (
      <>
        <div className="trace-meta">
          <Tag color="cyan">{String(payload.name ?? 'tool')}</Tag>
        </div>
        <JsonView value={payload.args ?? {}} maxHeight={280} />
      </>
    )
  }
  if (event.type === 'TOOL_RESULT') {
    return (
      <>
        <div className="trace-meta">
          <Tag color="cyan">{String(payload.name ?? 'tool')}</Tag>
        </div>
        <JsonView value={payload.result ?? {}} maxHeight={360} />
      </>
    )
  }
  if (event.type === 'ERROR') {
    return <Alert type="error" showIcon message={asText(payload.message)} />
  }
  if (event.type === 'ARTIFACT') {
    return (
      <div className="trace-meta">
        <Tag color="geekblue">{String(payload.kind ?? '')}</Tag>
        <span>{String(payload.title ?? '')}</span>
      </div>
    )
  }
  if (event.type === 'CONFIRMATION') {
    return <JsonView value={payload} maxHeight={240} />
  }
  return <JsonView value={payload} maxHeight={300} />
}

function traceLabel(event: TraceEvent) {
  const agent = typeof event.payload?.agent === 'string' ? event.payload.agent : null
  const agentTitle =
    typeof event.payload?.agent_title === 'string' ? event.payload.agent_title : null
  return (
    <Space size={6} wrap>
      <Tag color={EVENT_COLORS[event.type] ?? 'default'} className="trace-type-tag">
        {EVENT_LABELS[event.type] ?? event.type}
      </Tag>
      {agent ? <Tag color="purple">{agentTitle ?? reviewAgentLabel(agent)}</Tag> : null}
      <span className="trace-seq">#{event.seq}</span>
      {event.duration_ms !== null && event.duration_ms !== undefined ? (
        <span className="muted">{formatDuration(event.duration_ms)}</span>
      ) : null}
    </Space>
  )
}

export function TraceDrawer({
  open,
  onClose,
  run,
}: {
  open: boolean
  onClose: () => void
  run: StageRunDetail | undefined
}) {
  const events = run?.trace_events ?? []
  const defaultOpen = events
    .filter((event) =>
      ['SYSTEM_PROMPT', 'USER_PROMPT', 'REASONING', 'LLM_RESPONSE'].includes(event.type),
    )
    .map((event) => String(event.seq))
  const items: CollapseProps['items'] = events.map((event) => ({
    key: String(event.seq),
    label: traceLabel(event),
    children: eventBody(event),
  }))

  return (
    <Drawer
      open={open}
      onClose={onClose}
      width="min(920px, 96vw)"
      title={
        run ? (
          <Space size={10} wrap>
            <span>
              第 {run.run_no} 次对话 · {run.stage_title}
            </span>
            <StatusTag status={run.status} />
          </Space>
        ) : (
          '对话轨迹'
        )
      }
    >
      {!run ? (
        <Empty description="请选择一个阶段对话" />
      ) : (
        <div className="trace-drawer-body">
          <RunMetrics run={run} />
          <TokenBreakdown run={run} />
          <div className="trace-time muted">
            开始 {formatDateTime(run.started_at)} · 结束 {formatDateTime(run.finished_at)} · token 来源：{' '}
            {tokenSourceLabel(run.token_source)}
          </div>
          {run.status === 'FAILED' && run.error ? (
            <Alert type="error" showIcon message="本次阶段执行失败" description={run.error} />
          ) : null}
          {run.trace_redacted ? (
            <Alert
              type="info"
              showIcon
              message="交付空间仅展示阶段产物与确认记录"
              description={run.trace_notice}
            />
          ) : null}
          {items.length ? (
            <Collapse
              key={run.id}
              items={items}
              defaultActiveKey={defaultOpen}
              className="trace-collapse"
            />
          ) : (
            <Empty description="本次对话没有记录 trace 事件" />
          )}
        </div>
      )}
    </Drawer>
  )
}
