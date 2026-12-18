import { useEffect, useState } from 'react'
import { Alert, App as AntdApp, Button, Input, Modal, Select, Space, Spin } from 'antd'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, apiErrorMessage } from '../api'
import type {
  InstanceDetail,
  RuntimeSettings,
  StageRunDetail,
  StageRunRequest,
  StageView,
} from '../types'
import { isRuntimeChoiceValid, renderRuntimeModel } from '../utils'

export function RuntimeModelFields({
  settings,
  runtimeKey,
  modelKey,
  onChange,
}: {
  settings: RuntimeSettings | undefined
  runtimeKey: string
  modelKey: string | null
  onChange: (runtimeKey: string, modelKey: string | null) => void
}) {
  if (!settings) {
    return (
      <div className="field-loading">
        <Spin size="small" /> 正在读取 Runtime / Model 列表…
      </div>
    )
  }
  const runtime = settings.runtimes.find((item) => item.key === runtimeKey)
  const isNative = runtimeKey === 'native'
  const runtimeOptions = settings.runtimes.map((item) => ({
    value: item.key,
    label: item.available ? item.label : `${item.label}（不可用）`,
    disabled: !item.available,
  }))
  const supportedModels = runtime?.supported_models ?? []
  const modelOptions = settings.models.map((item) => ({
    value: item.key,
    label: item.label,
    disabled: !item.available || (isNative && !supportedModels.includes(item.key)),
  }))

  const handleRuntimeChange = (value: string) => {
    if (value === 'native') {
      const targetRuntime = settings.runtimes.find((item) => item.key === value)
      const targetSupported = targetRuntime?.supported_models ?? []
      const candidates = settings.models.filter(
        (item) => item.available && targetSupported.includes(item.key),
      )
      const nextModel =
        candidates.find((item) => item.key === modelKey)?.key ?? candidates[0]?.key ?? null
      onChange(value, nextModel)
    } else {
      onChange(value, null)
    }
  }

  return (
    <div className="runtime-fields">
      <div className="field-block">
        <div className="field-label">Runtime（执行架构）</div>
        <Select
          className="field-select"
          value={runtimeKey}
          onChange={handleRuntimeChange}
          options={runtimeOptions}
          placeholder="选择 Runtime"
        />
        {runtime ? <div className="field-hint">{runtime.description}</div> : null}
        {runtime && !runtime.available ? (
          <Alert
            className="field-alert"
            type="warning"
            showIcon
            message={`${runtime.label} 当前不可用：${runtime.unavailable_reason || '未配置'}`}
          />
        ) : null}
      </div>

      {isNative ? (
        <div className="field-block">
          <div className="field-label">Model</div>
          <Select
            className="field-select"
            value={modelKey ?? undefined}
            onChange={(value) => onChange(runtimeKey, value ?? null)}
            options={modelOptions}
            placeholder="选择模型"
          />
          {modelKey ? (
            <div className="field-hint">
              {settings.models.find((item) => item.key === modelKey)?.provider ?? 'provider'} ·{' '}
              {settings.models.find((item) => item.key === modelKey)?.model ?? modelKey}
            </div>
          ) : (
            <Alert
              className="field-alert"
              type="warning"
              showIcon
              message="native Runtime 需要选择一个可用模型。"
            />
          )}
        </div>
      ) : runtime ? (
        <Alert
          className="field-alert"
          type="info"
          showIcon
          message="该 Runtime 自行管理模型；当前选择只记录执行架构。"
        />
      ) : null}
    </div>
  )
}

export function RunDialog({
  open,
  instance,
  stage,
  onCancel,
  onCompleted,
}: {
  open: boolean
  instance: InstanceDetail
  stage: StageView | null
  onCancel: () => void
  onCompleted: (run: StageRunDetail) => void
}) {
  const { message } = AntdApp.useApp()
  const [runtimeKey, setRuntimeKey] = useState(instance.runtime_key)
  const [modelKey, setModelKey] = useState<string | null>(instance.model_key)
  const [feedback, setFeedback] = useState('')
  const [content, setContent] = useState(instance.feature.description)
  const settingsQuery = useQuery({
    queryKey: ['runtime-settings'],
    queryFn: api.getRuntimeSettings,
    enabled: open,
  })
  const settings = settingsQuery.data

  const latest = stage?.latest_run ?? null
  const isRerun = !!stage && stage.runs.length > 0
  const previousRejectedComment =
    latest && latest.status === 'REJECTED' ? latest.approval?.comment ?? '' : ''

  useEffect(() => {
    if (!open) return
    setRuntimeKey(instance.runtime_key)
    setModelKey(instance.model_key)
    setFeedback(previousRejectedComment)
    setContent(instance.feature.description)
  }, [open, instance.id, stage?.stage])

  const mutation = useMutation({
    mutationFn: (payload: StageRunRequest) =>
      api.runStage(instance.id, stage!.stage, payload),
    onSuccess: (run) => {
      onCompleted(run)
      onCancel()
    },
    onError: (error) => {
      message.error(apiErrorMessage(error))
    },
  })

  if (!stage) return null
  const isRequirementDescription = stage.stage === 'REQUIREMENT_DESCRIPTION'
  const runtimeValid = isRuntimeChoiceValid(settings, runtimeKey, modelKey)
  const canRun =
    runtimeValid && (!isRequirementDescription || content.trim().length > 0)
  const running = mutation.isPending
  const title = isRerun ? `重新执行 · ${stage.title}` : `运行阶段 · ${stage.title}`

  const handleRun = () => {
    if (!stage || !canRun || running) return
    mutation.mutate({
      runtime_key: runtimeKey,
      model_key: runtimeKey === 'native' ? modelKey : null,
      content: isRequirementDescription ? content : null,
      feedback: isRequirementDescription ? null : feedback.trim() || null,
    })
  }

  return (
    <Modal
      open={open}
      title={title}
      width={640}
      onCancel={() => {
        if (!running) onCancel()
      }}
      maskClosable={!running}
      closable={!running}
      destroyOnClose
      footer={
        <Space>
          <Button onClick={onCancel} disabled={running}>
            取消
          </Button>
          <Button
            type="primary"
            onClick={handleRun}
            loading={running}
            disabled={!canRun || !settings}
          >
            {isRerun ? '重新执行' : '运行阶段'}
          </Button>
        </Space>
      }
    >
      <div className="dialog-body">
        <div className="dialog-stage-note">
          <strong>{stage.title}</strong>
          <span className="muted"> · {stage.owner_space_name}负责 · {stage.description}</span>
        </div>
        {isRerun ? (
          <Alert
            type="warning"
            showIcon
            message="重新执行会清空当前阶段上下文"
            description="新的对话不会继承本阶段旧对话；代码、分支、历史对话和已有产物会保留。上游变化后，下游阶段会被标记为已过期。"
            className="dialog-alert"
          />
        ) : null}
        {settingsQuery.isError ? (
          <Alert
            type="error"
            showIcon
            message="Runtime / Model 列表读取失败"
            description={apiErrorMessage(settingsQuery.error)}
            className="dialog-alert"
          />
        ) : null}
        <RuntimeModelFields
          settings={settings}
          runtimeKey={runtimeKey}
          modelKey={modelKey}
          onChange={(nextRuntime, nextModel) => {
            setRuntimeKey(nextRuntime)
            setModelKey(nextModel)
          }}
        />
        {settings ? (
          <div className="field-hint">
            当前选择：{renderRuntimeModel(runtimeKey, modelKey)}
            {runtimeValid ? '' : '（不可用，请更换）'}
          </div>
        ) : null}
        {isRequirementDescription ? (
          <div className="field-block">
            <div className="field-label">需求描述</div>
            <Input.TextArea
              value={content}
              onChange={(event) => setContent(event.target.value)}
              rows={8}
              maxLength={8000}
              disabled={running}
              placeholder="写清目标、范围、验收标准，以及可引用的产品树功能。"
            />
            <div className="field-hint">
              需求描述会作为本阶段产物保存；确认后该产物锁定，后续修改需要重新执行本阶段。
            </div>
          </div>
        ) : (
          <div className="field-block">
            <div className="field-label">{isRerun ? '反馈（可选）' : '补充说明（可选）'}</div>
            <Input.TextArea
              value={feedback}
              onChange={(event) => setFeedback(event.target.value)}
              rows={3}
              placeholder="哪里不对、希望怎样调整。把它当作给 Agent 的下一轮反馈。"
              maxLength={2000}
              disabled={running}
            />
          </div>
        )}
        {running ? (
          <Alert
            type="info"
            showIcon
            message="Agent 正在执行阶段任务…"
            description="真实模型调用可能需要数十秒到数分钟；请保持本页面打开。运行完成后会生成新的对话记录，并等待人工确认。"
            className="dialog-alert"
          />
        ) : null}
      </div>
    </Modal>
  )
}

export function InstanceSettingsModal({
  open,
  instance,
  onCancel,
  onSaved,
}: {
  open: boolean
  instance: InstanceDetail
  onCancel: () => void
  onSaved: () => void
}) {
  const { message } = AntdApp.useApp()
  const queryClient = useQueryClient()
  const [runtimeKey, setRuntimeKey] = useState(instance.runtime_key)
  const [modelKey, setModelKey] = useState<string | null>(instance.model_key)
  const settingsQuery = useQuery({
    queryKey: ['runtime-settings'],
    queryFn: api.getRuntimeSettings,
    enabled: open,
  })
  const settings = settingsQuery.data

  useEffect(() => {
    if (!open) return
    setRuntimeKey(instance.runtime_key)
    setModelKey(instance.model_key)
  }, [open, instance.id])

  const mutation = useMutation({
    mutationFn: (payload: { runtime_key: string; model_key: string | null }) =>
      api.updateInstanceSettings(instance.id, payload),
    onSuccess: async () => {
      message.success('已更新实例默认 Runtime / 模型')
      await queryClient.invalidateQueries({ queryKey: ['instance', instance.id] })
      await queryClient.invalidateQueries({ queryKey: ['instances'] })
      onSaved()
    },
    onError: (error) => {
      message.error(apiErrorMessage(error))
    },
  })

  const canSave = isRuntimeChoiceValid(settings, runtimeKey, modelKey)
  return (
    <Modal
      open={open}
      title="实例默认 Runtime / 模型"
      width={560}
      onCancel={mutation.isPending ? undefined : onCancel}
      maskClosable={!mutation.isPending}
      closable={!mutation.isPending}
      destroyOnClose
      footer={
        <Space>
          <Button onClick={onCancel} disabled={mutation.isPending}>
            取消
          </Button>
          <Button
            type="primary"
            loading={mutation.isPending}
            disabled={!canSave || !settings}
            onClick={() => {
              if (!canSave) return
              mutation.mutate({
                runtime_key: runtimeKey,
                model_key: runtimeKey === 'native' ? modelKey : null,
              })
            }}
          >
            保存
          </Button>
        </Space>
      }
    >
      <div className="dialog-body">
        <div className="dialog-stage-note">
          <strong>{instance.feature.code}</strong> · {instance.feature.title}
        </div>
        <Alert
          type="info"
          showIcon
          message="这里修改的是该 Brain 实例的默认执行架构与模型。"
          description="单次阶段运行仍可在运行弹窗中覆盖；每次 Stage Run 会记录实际使用的 Runtime / Model。"
          className="dialog-alert"
        />
        <RuntimeModelFields
          settings={settings}
          runtimeKey={runtimeKey}
          modelKey={modelKey}
          onChange={(nextRuntime, nextModel) => {
            setRuntimeKey(nextRuntime)
            setModelKey(nextModel)
          }}
        />
      </div>
    </Modal>
  )
}
