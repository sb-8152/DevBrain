import { Button, Space, Tag, Tooltip } from 'antd'
import { PlayCircleOutlined } from '@ant-design/icons'
import type { StageView } from '../types'
import { formatDuration, formatTokens } from '../utils'
import { Panel, StatusTag } from './ui'

export function StageRail({
  stages,
  selectedStageValue,
  onSelectStage,
  onRunStage,
}: {
  stages: StageView[]
  selectedStageValue: string | undefined
  onSelectStage: (stage: StageView) => void
  onRunStage: (stage: StageView) => void
}) {
  return (
    <Panel
      title={
        <Space size={8}>
          <span>阶段流程</span>
          <Tag color="purple">{stages.length} 个阶段</Tag>
        </Space>
      }
      className="stage-rail-panel"
    >
      <div className="stage-rail-hint">每个阶段都需要人工确认；重新执行会保留代码和历史对话。</div>
      <div className="stage-rail">
        {stages.map((stage) => {
          const latest = stage.latest_run
          const stateClass = stage.state.toLowerCase().replace(/_/g, '-')
          const active = selectedStageValue === stage.stage
          return (
            <div
              key={stage.stage}
              className={`stage-item ${active ? 'active' : ''} ${stage.is_current ? 'current' : ''}`}
              onClick={() => onSelectStage(stage)}
              role="button"
              tabIndex={0}
              onKeyDown={(event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault()
                  onSelectStage(stage)
                }
              }}
            >
              <div className={`stage-index ${stateClass}`}>{stage.order}</div>
              <div className="stage-item-main">
                <div className="stage-item-head">
                  <span className="stage-item-title">{stage.title}</span>
                  <Space size={4}>
                    {stage.is_current ? <Tag color="blue">当前</Tag> : null}
                    <StatusTag status={stage.state} />
                  </Space>
                </div>
                <div className="stage-item-meta">
                  <span>{stage.owner_space_name}</span>
                  {latest ? (
                    <>
                      <span>·</span>
                      <span>第 {latest.run_no} 次对话</span>
                      <span>·</span>
                      <span>{formatTokens(latest.total_tokens)} tokens</span>
                      <span>·</span>
                      <span>{formatDuration(latest.duration_ms)}</span>
                    </>
                  ) : (
                    <span>· 尚未开始</span>
                  )}
                </div>
                {latest?.stale_reason ? (
                  <div className="stage-item-warning">{latest.stale_reason}</div>
                ) : null}
              </div>
              <Tooltip title={stage.can_run ? (stage.runs.length ? '重新执行此阶段' : '运行此阶段') : stage.run_block_reason ?? '当前不可运行'}>
                <Button
                  type="text"
                  size="small"
                  icon={<PlayCircleOutlined />}
                  className="stage-run-btn"
                  disabled={!stage.can_run}
                  onClick={(event) => {
                    event.stopPropagation()
                    if (stage.can_run) onRunStage(stage)
                  }}
                />
              </Tooltip>
            </div>
          )
        })}
      </div>
    </Panel>
  )
}
