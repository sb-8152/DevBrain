import { useState } from 'react'
import { Alert, App as AntdApp, Button, Input, Modal, Space, Tag } from 'antd'
import { CheckCircleOutlined, CloseCircleOutlined } from '@ant-design/icons'
import type { StageRunDetail, StageView } from '../types'
import { statusLabel } from '../utils'
import { Panel } from './ui'
import { useSession } from '../session'

export function ApprovalPanel({
  run,
  stage,
  selectedOption,
  confirming,
  onConfirm,
  onReject,
}: {
  run: StageRunDetail
  stage: StageView
  selectedOption: string | null
  confirming: boolean
  onConfirm: (selectedOption: string | null) => void
  onReject: (comment: string) => Promise<boolean>
}) {
  const { user } = useSession()
  const { message } = AntdApp.useApp()
  const [rejectOpen, setRejectOpen] = useState(false)
  const [rejectComment, setRejectComment] = useState('')
  const [rejecting, setRejecting] = useState(false)

  if (!(run.status === 'AWAITING_CONFIRMATION' && run.can_confirm)) {
    return null
  }

  const isDesign = stage.stage === 'SOLUTION_DESIGN'
  const options = run.approval?.options ?? []
  const recommended = options.find((option) => option.recommended)
  const selected = options.find((option) => option.id === selectedOption)
  const nonRecommended = isDesign && !!selectedOption && selectedOption !== recommended?.id

  const submitReject = async () => {
    const comment = rejectComment.trim()
    if (!comment) {
      message.warning('请填写驳回原因。')
      return
    }
    setRejecting(true)
    try {
      const ok = await onReject(comment)
      if (ok) {
        setRejectOpen(false)
        setRejectComment('')
      }
    } finally {
      setRejecting(false)
    }
  }

  return (
    <Panel
      className="approval-panel"
      title={
        <Space>
          <CheckCircleOutlined />
          人工确认
        </Space>
      }
    >
      <div className="approval-meta">
        <span>
          确认人：<strong>{user.display_name}</strong>（{user.space_name}）
        </span>
        <Tag color="gold">{statusLabel(run.status)}</Tag>
      </div>
      <div className="approval-copy">
        本次对话等待确认。确认后下一阶段才可以运行；如果结果不符合预期，可以驳回并填写原因，下一轮反馈会包含这段说明。
      </div>
      {isDesign && selected ? (
        <div className="approval-selected">
          <div>
            当前选择：<strong>{selected.id}</strong> · {selected.title}
          </div>
          <div className="muted">{selected.tradeoffs}</div>
        </div>
      ) : null}
      {nonRecommended ? (
        <Alert
          type="warning"
          showIcon
          message="选择的是非推荐方案"
          description={`确认后会自动按选项 ${selectedOption} 重新设计方案：当前对话标记为已确认，并生成一次新的方案设计对话。已有的下游阶段会被标记为已过期。`}
          className="approval-alert"
        />
      ) : null}
      <Space size={10}>
        <Button
          type="primary"
          icon={<CheckCircleOutlined />}
          loading={confirming}
          disabled={isDesign && !selectedOption}
          onClick={() => onConfirm(isDesign ? selectedOption : null)}
        >
          {isDesign ? (nonRecommended ? '按此选项重新设计' : '确认方案') : '确认'}
        </Button>
        <Button
          danger
          icon={<CloseCircleOutlined />}
          onClick={() => setRejectOpen(true)}
          disabled={confirming || rejecting}
        >
          驳回
        </Button>
      </Space>

      <Modal
        open={rejectOpen}
        title="驳回本次对话"
        onCancel={() => {
          if (!rejecting) setRejectOpen(false)
        }}
        maskClosable={!rejecting}
        closable={!rejecting}
        okText="确认驳回"
        okButtonProps={{ danger: true, loading: rejecting }}
        onOk={() => void submitReject()}
        cancelButtonProps={{ disabled: rejecting }}
        destroyOnClose
      >
        <Input.TextArea
          value={rejectComment}
          onChange={(event) => setRejectComment(event.target.value)}
          rows={4}
          maxLength={2000}
          placeholder="例如：扩展点边界不对，业务工程不应包含医院专属规则。请重新设计。"
          disabled={rejecting}
        />
      </Modal>
    </Panel>
  )
}
