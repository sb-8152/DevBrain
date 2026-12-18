import { useEffect, useState, type ReactNode } from 'react'
import {
  Alert,
  App as AntdApp,
  Button,
  Col,
  Empty,
  Input,
  Modal,
  Result,
  Row,
  Space,
  Spin,
  Table,
  Tabs,
  Tag,
  Tooltip,
  Typography,
} from 'antd'
import type { ColumnsType } from 'antd/es/table'
import {
  ApartmentOutlined,
  ClockCircleOutlined,
  CloudUploadOutlined,
  EditOutlined,
  FileTextOutlined,
  MessageOutlined,
  PlayCircleOutlined,
  SettingOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api, apiErrorMessage } from '../api'
import { useSession } from '../session'
import type {
  BranchInfo,
  DeploymentInfo,
  InstanceDetail,
  StageRunDetail,
  StageRunSummary,
  StageView,
} from '../types'
import { ApprovalPanel } from '../components/ApprovalPanel'
import { RunDialog, InstanceSettingsModal } from '../components/RunDialogs'
import { StageArtifact } from '../components/StageArtifact'
import { StageRail } from '../components/StageRail'
import { TraceDrawer } from '../components/TraceDrawer'
import {
  EmptyBlock,
  MarkdownView,
  PageHeader,
  Panel,
  RunMetrics,
  SpaceTag,
  StatusTag,
} from '../components/ui'
import {
  defaultStageFor,
  formatDateTime,
  formatDuration,
  formatTokens,
  renderRuntimeModel,
  shortenCommit,
} from '../utils'

const branchColumns: ColumnsType<BranchInfo> = [
  {
    title: '工程',
    dataIndex: 'project_name',
    render: (_, record) => <Typography.Text strong>{record.project_name}</Typography.Text>,
  },
  {
    title: '分支',
    dataIndex: 'name',
    render: (_, record) => <Typography.Text code>{record.name}</Typography.Text>,
  },
  {
    title: 'HEAD',
    render: (_, record) => <Typography.Text code>{shortenCommit(record.head_commit)}</Typography.Text>,
  },
  {
    title: '基线',
    render: (_, record) => (
      <Typography.Text code>
        {record.base_branch}@{shortenCommit(record.base_commit, 8)}
      </Typography.Text>
    ),
  },
  {
    title: '自动推送',
    render: (_, record) =>
      record.pushed_at ? (
        <Tooltip title={formatDateTime(record.pushed_at)}>
          <Tag color="green">已推送</Tag>
        </Tooltip>
      ) : (
        <Tag color="red">未推送</Tag>
      ),
  },
]

const deploymentColumns: ColumnsType<DeploymentInfo> = [
  {
    title: '工程',
    dataIndex: 'project_name',
    render: (_, record) => <Typography.Text strong>{record.project_name ?? '—'}</Typography.Text>,
  },
  {
    title: '状态',
    render: (_, record) => <StatusTag status={record.status} />,
  },
  {
    title: '环境',
    render: (_, record) => (
      <Space size={6}>
        <Tag>{record.environment}</Tag>
        {record.simulated ? <Tag color="gold">模拟</Tag> : null}
      </Space>
    ),
  },
  {
    title: '地址',
    render: (_, record) => <Typography.Text code copyable>{record.url}</Typography.Text>,
  },
  {
    title: '耗时',
    render: (_, record) => <span className="muted">{formatDuration(record.duration_ms)}</span>,
  },
  {
    title: '创建时间',
    render: (_, record) => <span className="muted">{formatDateTime(record.created_at)}</span>,
  },
]

function MetricTile({
  icon,
  label,
  value,
  hint,
}: {
  icon: ReactNode
  label: string
  value: string
  hint?: string
}) {
  return (
    <div className="metric-tile">
      <div className="metric-tile-icon">{icon}</div>
      <div>
        <div className="metric-tile-label">{label}</div>
        <div className="metric-tile-value">{value}</div>
        {hint ? <div className="metric-tile-hint">{hint}</div> : null}
      </div>
    </div>
  )
}

export default function WorkspacePage() {
  const { instanceId: instanceIdParam } = useParams<{ instanceId: string }>()
  const instanceId = Number(instanceIdParam)
  const { isRD, isDelivery, user } = useSession()
  const { message } = AntdApp.useApp()
  const queryClient = useQueryClient()
  const [searchParams, setSearchParams] = useSearchParams()

  const instanceQuery = useQuery({
    queryKey: ['instance', instanceId],
    queryFn: () => api.getInstance(instanceId),
    enabled: Number.isFinite(instanceId),
  })
  const instance = instanceQuery.data
  const stages = instance?.stages ?? []
  const stageParam = searchParams.get('stage')
  const runIdParam = searchParams.get('runId')
  const stageFromParam = stages.find((stage) => stage.stage === stageParam)
  const selectedStage = stageFromParam ?? defaultStageFor(stages)
  const parsedRunId = runIdParam ? Number(runIdParam) : null
  const selectedRunId =
    parsedRunId !== null && Number.isFinite(parsedRunId)
      ? parsedRunId
      : selectedStage?.latest_run?.id ?? null

  const runQuery = useQuery({
    queryKey: ['run', selectedRunId],
    queryFn: () => api.getRun(selectedRunId as number),
    enabled: Boolean(selectedRunId) && Number.isFinite(selectedRunId),
  })
  const runDetail = runQuery.data

  const [selectedOption, setSelectedOption] = useState<string | null>(null)
  const [runTarget, setRunTarget] = useState<StageView | null>(null)
  const [traceOpen, setTraceOpen] = useState(false)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [editDescOpen, setEditDescOpen] = useState(false)
  const [editDescContent, setEditDescContent] = useState('')

  useEffect(() => {
    if (!runDetail) {
      setSelectedOption(null)
      return
    }
    const options = runDetail.approval?.options ?? []
    const initial =
      runDetail.approval?.selected_option ??
      options.find((option) => option.recommended)?.id ??
      options[0]?.id ??
      null
    setSelectedOption(initial)
  }, [runDetail?.id])

  useEffect(() => {
    setRunTarget(null)
    setTraceOpen(false)
    setSettingsOpen(false)
  }, [instanceId])

  const refreshInstance = () => {
    void queryClient.invalidateQueries({ queryKey: ['instance', instanceId] })
    void queryClient.invalidateQueries({ queryKey: ['instances'] })
    void queryClient.invalidateQueries({ queryKey: ['dashboard'] })
    void queryClient.invalidateQueries({ queryKey: ['features'] })
    if (instance) {
      void queryClient.invalidateQueries({ queryKey: ['feature', instance.feature.id] })
    }
  }

  const confirmMutation = useMutation({
    mutationFn: (variables: { runId: number; selectedOption: string | null }) =>
      api.confirmRun(variables.runId, { selected_option: variables.selectedOption }),
    onSuccess: (result) => {
      queryClient.setQueryData(['run', result.run.id], result.run)
      if (result.new_run) {
        queryClient.setQueryData(['run', result.new_run.id], result.new_run)
        const next = new URLSearchParams(searchParams)
        next.set('stage', result.new_run.stage)
        next.set('runId', String(result.new_run.id))
        setSearchParams(next, { replace: true })
        if (result.new_run.status === 'FAILED') {
          message.error(`按所选方案重新设计失败：${result.new_run.error ?? '请查看对话轨迹'}`)
        } else {
          message.success('已按所选方案发起新的设计对话')
        }
      } else {
        message.success('已确认。下一阶段现在可以运行。')
      }
      if (result.rerun_error) {
        message.error(result.rerun_error)
      }
      refreshInstance()
    },
    onError: (err) => {
      message.error(apiErrorMessage(err))
    },
  })

  const rejectMutation = useMutation({
    mutationFn: (variables: { runId: number; comment: string }) =>
      api.rejectRun(variables.runId, variables.comment),
    onSuccess: (result) => {
      queryClient.setQueryData(['run', result.id], result)
      refreshInstance()
      message.success('已驳回。可以重新执行，并在运行弹窗里填写反馈。')
    },
  })

  const descMutation = useMutation({
    mutationFn: (content: string) => api.updateRequirementDescription(instanceId, content),
    onSuccess: (updated: InstanceDetail) => {
      queryClient.setQueryData(['instance', instanceId], updated)
      setEditDescOpen(false)
      message.success('需求描述已更新')
      refreshInstance()
      void queryClient.invalidateQueries({ queryKey: ['run'] })
    },
    onError: (err) => {
      message.error(apiErrorMessage(err))
    },
  })

  const updateParams = (stageValue: string, runId: number | null) => {
    const next = new URLSearchParams(searchParams)
    next.set('stage', stageValue)
    if (runId !== null) next.set('runId', String(runId))
    else next.delete('runId')
    setSearchParams(next, { replace: true })
  }

  const selectStage = (stage: StageView) => {
    updateParams(stage.stage, stage.latest_run?.id ?? null)
    setTraceOpen(false)
  }

  const selectRun = (run: StageRunSummary) => {
    if (!selectedStage) return
    updateParams(selectedStage.stage, run.id)
  }

  const handleRunCompleted = (stageValue: string, run: StageRunDetail) => {
    queryClient.setQueryData(['run', run.id], run)
    updateParams(stageValue, run.id)
    setRunTarget(null)
    refreshInstance()
    if (run.status === 'FAILED') {
      message.error(`阶段执行失败：${run.error ?? '请查看对话轨迹'}`)
    } else {
      message.success(`第 ${run.run_no} 次对话已生成，等待人工确认`)
    }
  }

  const handleConfirm = (option: string | null) => {
    if (!runDetail) return
    confirmMutation.mutate({ runId: runDetail.id, selectedOption: option })
  }

  const handleReject = async (comment: string): Promise<boolean> => {
    if (!runDetail) return false
    try {
      await rejectMutation.mutateAsync({ runId: runDetail.id, comment })
      return true
    } catch (err) {
      message.error(apiErrorMessage(err))
      return false
    }
  }

  if (!Number.isFinite(instanceId)) {
    return <Result status="404" title="Brain 实例不存在" />
  }
  if (instanceQuery.isLoading) {
    return (
      <div className="page-loading">
        <Spin size="large" />
      </div>
    )
  }
  if (instanceQuery.isError || !instance) {
    return (
      <Result
        status="error"
        title="Brain 工作区加载失败"
        subTitle={apiErrorMessage(instanceQuery.error)}
        extra={<Button onClick={() => void instanceQuery.refetch()}>重试</Button>}
      />
    )
  }

  const selectedStageState = selectedStage?.state ?? 'NOT_STARTED'
  const canEditDescription =
    isDelivery &&
    selectedStage?.stage === 'REQUIREMENT_DESCRIPTION' &&
    !['CONFIRMED', 'STALE', 'RUNNING'].includes(selectedStageState)

  const staleStages = stages.filter((stage) => stage.state === 'STALE')
  const currentStageText =
    instance.current_stage_title ??
    (instance.status === 'COMPLETED'
      ? '已完成'
      : instance.handed_to_rd
        ? '已移交研发'
        : '—')
  const tokensLabel = isRD ? '累计 Tokens' : '可见阶段 Tokens'
  const durationLabel = isRD ? '累计耗时' : '可见阶段耗时'
  const isHistoricalRun =
    !!runDetail && !!selectedStage?.latest_run && runDetail.id !== selectedStage.latest_run.id

  const openEditDescription = () => {
    setEditDescContent(instance.feature.description || '')
    setEditDescOpen(true)
  }

  const stageActionButtons = selectedStage ? (
    <Space wrap size={8}>
      {canEditDescription ? (
        <Button icon={<EditOutlined />} onClick={openEditDescription}>
          编辑需求描述
        </Button>
      ) : null}
      {runDetail ? (
        <Button icon={<MessageOutlined />} onClick={() => setTraceOpen(true)}>
          对话轨迹
        </Button>
      ) : null}
      <Tooltip
        title={
          selectedStage.can_run
            ? selectedStage.runs.length
              ? '重新执行当前阶段'
              : '运行当前阶段'
            : selectedStage.run_block_reason ?? '当前不可运行'
        }
      >
        <span>
          <Button
            type="primary"
            icon={<PlayCircleOutlined />}
            disabled={!selectedStage.can_run}
            onClick={() => setRunTarget(selectedStage)}
          >
            {selectedStage.runs.length ? '重新执行' : '运行阶段'}
          </Button>
        </span>
      </Tooltip>
    </Space>
  ) : null

  return (
    <>
      <PageHeader
        title={
          <Space size={10} wrap>
            <Tag color="geekblue">{instance.feature.code}</Tag>
            <span>{instance.feature.title}</span>
          </Space>
        }
        tags={
          <Space size={6} wrap>
            <StatusTag status={instance.status} />
            <SpaceTag space={user.space_kind} />
          </Space>
        }
        subtitle={`创建于 ${formatDateTime(instance.created_at)} · 默认 Runtime / Model：${renderRuntimeModel(
          instance.runtime_key,
          instance.model_key,
        )}`}
        extra={
          <Space wrap>
            <Link to={`/hub/${instance.feature.id}`}>
              <Button icon={<FileTextOutlined />}>需求回填</Button>
            </Link>
            {isRD ? (
              <Button icon={<SettingOutlined />} onClick={() => setSettingsOpen(true)}>
                实例设置
              </Button>
            ) : null}
          </Space>
        }
      />

      <div className="metric-strip">
        <MetricTile
          icon={<ThunderboltOutlined />}
          label={tokensLabel}
          value={formatTokens(instance.totals.total_tokens)}
          hint={`${instance.totals.runs} 次阶段对话`}
        />
        <MetricTile
          icon={<ClockCircleOutlined />}
          label={durationLabel}
          value={formatDuration(instance.totals.duration_ms)}
          hint="跨阶段累计执行耗时"
        />
        <MetricTile
          icon={<MessageOutlined />}
          label="阶段对话"
          value={String(instance.totals.runs)}
          hint="每次运行都是独立的“第 N 次对话”"
        />
        <MetricTile
          icon={<ApartmentOutlined />}
          label="当前阶段"
          value={currentStageText}
          hint={isRD ? '由研发空间推进' : '交付仅查看前两个阶段'}
        />
        {isRD ? (
          <MetricTile
            icon={<CloudUploadOutlined />}
            label="分支 / 部署"
            value={`${instance.branch_count ?? 0} / ${instance.deployment_count ?? 0}`}
            hint="各工程自动推送与模拟部署"
          />
        ) : null}
      </div>

      {isDelivery && instance.handed_to_rd ? (
        <Alert
          className="workspace-alert"
          type="info"
          showIcon
          message="已移交研发空间"
          description="交付仍可查看需求描述和需求提取结果，以及 Requirement Hub 回填；方案、代码、审查和部署工作区由研发空间继续。"
        />
      ) : null}

      {staleStages.length ? (
        <Alert
          className="workspace-alert"
          type="warning"
          showIcon
          message={`有 ${staleStages.length} 个阶段因上游变更已过期`}
          description={`${staleStages
            .map((stage) => stage.title)
            .join('、')} 的最新对话已被标记为 STALE。请先确认当前上游阶段，再按顺序重新执行。`}
        />
      ) : null}

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={7} xl={6}>
          <div className="stage-rail-sticky">
            <StageRail
              stages={stages}
              selectedStageValue={selectedStage?.stage}
              onSelectStage={selectStage}
              onRunStage={(stage) => setRunTarget(stage)}
            />
          </div>
        </Col>
        <Col xs={24} lg={17} xl={18}>
          {!selectedStage ? (
            <Panel>
              <Empty description="这个实例还没有可见阶段" />
            </Panel>
          ) : (
            <Panel
              className="stage-detail-panel"
              title={
                <Space size={8} wrap>
                  <span>{selectedStage.title}</span>
                  <SpaceTag space={selectedStage.owner_space} />
                </Space>
              }
              extra={stageActionButtons}
            >
              <div className="stage-panel-description">{selectedStage.description}</div>
              {runQuery.isLoading ? (
                <div className="inline-loading">
                  <Spin />
                </div>
              ) : runQuery.isError ? (
                <Alert
                  type="error"
                  showIcon
                  message="对话详情加载失败"
                  description={apiErrorMessage(runQuery.error)}
                  action={
                    <Button size="small" onClick={() => void runQuery.refetch()}>
                      重试
                    </Button>
                  }
                />
              ) : runDetail ? (
                <>
                  <div className="run-header">
                    <Space size={8} wrap>
                      <Tag color="geekblue">第 {runDetail.run_no} 次对话</Tag>
                      <StatusTag status={runDetail.status} />
                      {isHistoricalRun ? <Tag>历史对话</Tag> : null}
                      {runDetail.preferred_option_id ? (
                        <Tag color="purple">按方案 {runDetail.preferred_option_id} 重新设计</Tag>
                      ) : null}
                    </Space>
                    <RunMetrics run={runDetail} />
                    <div className="run-time muted">
                      开始 {formatDateTime(runDetail.started_at)}
                      {runDetail.finished_at ? ` · 结束 ${formatDateTime(runDetail.finished_at)}` : ''}
                    </div>
                    {selectedStage.runs.length ? (
                      <div className="run-history">
                        <span className="muted">对话历史</span>
                        <Space wrap size={[6, 6]}>
                          {selectedStage.runs.map((run) => (
                            <Button
                              key={run.id}
                              size="small"
                              type={run.id === selectedRunId ? 'primary' : 'default'}
                              onClick={() => selectRun(run)}
                            >
                              第 {run.run_no} 次
                            </Button>
                          ))}
                        </Space>
                      </div>
                    ) : null}
                    {runDetail.feedback ? (
                      <div className="feedback-note">
                        <Tag color="blue">本轮反馈</Tag>
                        {runDetail.feedback}
                      </div>
                    ) : null}
                  </div>

                  {runDetail.status === 'FAILED' && runDetail.error ? (
                    <Alert
                      className="workspace-alert"
                      type="error"
                      showIcon
                      message="本次阶段执行失败"
                      description={runDetail.error}
                    />
                  ) : null}
                  {runDetail.status === 'STALE' ? (
                    <Alert
                      className="workspace-alert"
                      type="warning"
                      showIcon
                      message="这次对话已过期"
                      description={
                        runDetail.stale_reason ??
                        '上游阶段重新执行后，本次阶段对话需要重新运行才能继续。'
                      }
                    />
                  ) : null}
                  {runDetail.status === 'REJECTED' ? (
                    <Alert
                      className="workspace-alert"
                      type="warning"
                      showIcon
                      message="本次对话已被驳回"
                      description="可以查看下方确认记录中的原因，然后通过“重新执行”填写反馈并运行下一轮。"
                    />
                  ) : null}
                  {runDetail.status === 'AWAITING_CONFIRMATION' &&
                  !runDetail.can_confirm ? (
                    <Alert
                      className="workspace-alert"
                      type="info"
                      showIcon
                      message={`等待${selectedStage.owner_space_name}确认`}
                      description="当前对话已经完成，等待负责该阶段的空间进行人工确认。"
                    />
                  ) : null}

                  <StageArtifact
                    run={runDetail}
                    stage={selectedStage}
                    interactive={runDetail.can_confirm}
                    selectedOption={selectedOption}
                    onSelectOption={setSelectedOption}
                  />

                  <ApprovalPanel
                    run={runDetail}
                    stage={selectedStage}
                    selectedOption={selectedOption}
                    confirming={confirmMutation.isPending}
                    onConfirm={handleConfirm}
                    onReject={handleReject}
                  />

                  {runDetail.approval && runDetail.approval.status !== 'PENDING' ? (
                    <div className="approval-record">
                      <Space size={8} wrap>
                        <StatusTag status={runDetail.approval.status} />
                        <span className="muted">人工确认</span>
                        {runDetail.approval.approver ? (
                          <span>确认人：{runDetail.approval.approver.display_name}</span>
                        ) : null}
                        {runDetail.approval.decided_at ? (
                          <span className="muted">· {formatDateTime(runDetail.approval.decided_at)}</span>
                        ) : null}
                        {runDetail.approval.selected_option ? (
                          <Tag color="purple">选项 {runDetail.approval.selected_option}</Tag>
                        ) : null}
                      </Space>
                      {runDetail.approval.comment ? (
                        <div className="approval-record-comment">
                          备注：{runDetail.approval.comment}
                        </div>
                      ) : null}
                    </div>
                  ) : null}
                </>
              ) : (
                <>
                  {selectedStage.stage === 'REQUIREMENT_DESCRIPTION' ? (
                    <div className="stage-empty">
                      <div className="stage-empty-label">当前需求描述</div>
                      {instance.feature.description ? (
                        <MarkdownView content={instance.feature.description} />
                      ) : (
                        <EmptyBlock description="还没有需求描述。交付空间可以先编辑描述，再运行本阶段。" />
                      )}
                    </div>
                  ) : (
                    <EmptyBlock
                      description={`该阶段尚未执行。${selectedStage.owner_space_name}可以点击右上角按钮运行。`}
                    />
                  )}
                </>
              )}
            </Panel>
          )}
        </Col>
      </Row>

      {isRD ? (
        <Panel className="branches-panel" title="分支与部署">
          <Tabs
            items={[
              {
                key: 'branches',
                label: `代码分支 ${instance.branches?.length ?? 0}`,
                children: instance.branches?.length ? (
                  <Table<BranchInfo>
                    rowKey="id"
                    columns={branchColumns}
                    dataSource={instance.branches}
                    pagination={false}
                    size="small"
                    scroll={{ x: 780 }}
                  />
                ) : (
                  <Empty description="还没有分支。运行代码研发后，每个受影响工程会各拉一条分支并自动 push。" />
                ),
              },
              {
                key: 'deployments',
                label: `部署记录 ${instance.deployments?.length ?? 0}`,
                children: instance.deployments?.length ? (
                  <Table<DeploymentInfo>
                    rowKey="id"
                    columns={deploymentColumns}
                    dataSource={instance.deployments}
                    pagination={false}
                    size="small"
                    scroll={{ x: 820 }}
                  />
                ) : (
                  <Empty description="还没有部署验证记录。" />
                ),
              },
            ]}
          />
        </Panel>
      ) : null}

      <RunDialog
        open={!!runTarget}
        instance={instance}
        stage={runTarget}
        onCancel={() => setRunTarget(null)}
        onCompleted={(run) => {
          if (runTarget) handleRunCompleted(runTarget.stage, run)
        }}
      />

      <TraceDrawer open={traceOpen} onClose={() => setTraceOpen(false)} run={runDetail} />

      <InstanceSettingsModal
        open={settingsOpen}
        instance={instance}
        onCancel={() => setSettingsOpen(false)}
        onSaved={() => setSettingsOpen(false)}
      />

      <Modal
        open={editDescOpen}
        title="编辑需求描述"
        width={720}
        onCancel={() => {
          if (!descMutation.isPending) setEditDescOpen(false)
        }}
        maskClosable={!descMutation.isPending}
        closable={!descMutation.isPending}
        destroyOnClose
        footer={
          <Space>
            <Button onClick={() => setEditDescOpen(false)} disabled={descMutation.isPending}>
              取消
            </Button>
            <Button
              type="primary"
              loading={descMutation.isPending}
              disabled={!editDescContent.trim()}
              onClick={() => descMutation.mutate(editDescContent)}
            >
              保存
            </Button>
          </Space>
        }
      >
        <div className="dialog-body">
          <Alert
            type="info"
            showIcon
            message="需求描述确认后锁定"
            description="如果需要修改已确认的描述，请在重新执行“需求描述”阶段时，于运行弹窗中调整描述内容。"
            className="dialog-alert"
          />
          <Input.TextArea
            value={editDescContent}
            onChange={(event) => setEditDescContent(event.target.value)}
            rows={12}
            maxLength={8000}
            disabled={descMutation.isPending}
            placeholder="写清目标、范围、验收标准，以及可引用的产品树功能。"
          />
        </div>
      </Modal>
    </>
  )
}
