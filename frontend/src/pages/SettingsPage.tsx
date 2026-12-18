import { useEffect, useState } from 'react'
import { Alert, App as AntdApp, Button, Card, Col, Result, Row, Space, Spin, Tag, Typography } from 'antd'
import { ReloadOutlined, SaveOutlined } from '@ant-design/icons'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, apiErrorMessage } from '../api'
import { PageHeader, Panel, StatusTag } from '../components/ui'
import { RuntimeModelFields } from '../components/RunDialogs'
import { isRuntimeChoiceValid } from '../utils'

export default function SettingsPage() {
  const { message } = AntdApp.useApp()
  const queryClient = useQueryClient()
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['runtime-settings'],
    queryFn: api.getRuntimeSettings,
  })
  const [runtimeKey, setRuntimeKey] = useState('')
  const [modelKey, setModelKey] = useState<string | null>(null)

  useEffect(() => {
    if (!data) return
    setRuntimeKey(data.runtime_key)
    setModelKey(data.model_key)
  }, [data])

  const saveMutation = useMutation({
    mutationFn: () =>
      api.updateRuntimeSettings({
        runtime_key: runtimeKey,
        model_key: runtimeKey === 'native' ? modelKey : null,
      }),
    onSuccess: async () => {
      message.success('已保存全局默认 Runtime / Model')
      await queryClient.invalidateQueries({ queryKey: ['runtime-settings'] })
    },
    onError: (err) => {
      message.error(apiErrorMessage(err))
    },
  })

  if (isLoading) {
    return (
      <div className="page-loading">
        <Spin size="large" />
      </div>
    )
  }
  if (isError || !data) {
    return (
      <Result
        status="error"
        title="Runtime / Model 设置加载失败"
        subTitle={apiErrorMessage(error)}
        extra={<Button onClick={() => void refetch()}>重试</Button>}
      />
    )
  }

  const valid = isRuntimeChoiceValid(data, runtimeKey, modelKey)

  return (
    <>
      <PageHeader
        title="Runtime 设置"
        subtitle="执行架构和模型分开选择。全局默认用于新建 Brain 实例；实例与单阶段运行可以覆盖。"
        extra={
          <Button icon={<ReloadOutlined />} onClick={() => void refetch()}>
            刷新状态
          </Button>
        }
      />

      <Row gutter={[16, 16]}>
        <Col xs={24} xl={14}>
          <Panel title="全局默认执行架构与模型">
            <RuntimeModelFields
              settings={data}
              runtimeKey={runtimeKey}
              modelKey={modelKey}
              onChange={(nextRuntime, nextModel) => {
                setRuntimeKey(nextRuntime)
                setModelKey(nextModel)
              }}
            />
            {!valid ? (
              <Alert
                className="settings-alert"
                type="warning"
                showIcon
                message="当前选择不可用，请更换 Runtime 或模型。"
              />
            ) : null}
            <div className="settings-actions">
              <Button
                type="primary"
                icon={<SaveOutlined />}
                loading={saveMutation.isPending}
                disabled={!valid}
                onClick={() => saveMutation.mutate()}
              >
                保存为全局默认
              </Button>
            </div>
          </Panel>
        </Col>
        <Col xs={24} xl={10}>
          <Panel title="Runtime 状态">
            <div className="profile-list">
              {data.runtimes.map((runtime) => (
                <div className="profile-row" key={runtime.key}>
                  <div className="profile-row-head">
                    <Space size={8} wrap>
                      <Typography.Text strong>{runtime.label}</Typography.Text>
                      <StatusTag status={runtime.available ? 'ACTIVE' : 'FAILED'} text={runtime.available ? '可用' : '不可用'} />
                    </Space>
                    <Typography.Text code>{runtime.key}</Typography.Text>
                  </div>
                  <div className="muted">{runtime.description}</div>
                  {!runtime.available ? (
                    <div className="profile-reason">{runtime.unavailable_reason}</div>
                  ) : null}
                </div>
              ))}
            </div>
          </Panel>
        </Col>
      </Row>

      <Panel title="模型目录" className="settings-model-panel">
        <Row gutter={[12, 12]}>
          {data.models.map((model) => (
            <Col xs={24} md={12} xl={8} key={model.key}>
              <Card size="small" className="model-card">
                <div className="model-card-head">
                  <Space size={8} wrap>
                    <Typography.Text strong>{model.label}</Typography.Text>
                    <StatusTag status={model.available ? 'ACTIVE' : 'FAILED'} text={model.available ? '可用' : '不可用'} />
                  </Space>
                  <Tag>{model.provider}</Tag>
                </div>
                <div className="muted">
                  {model.model}
                  {model.base_url ? ` · ${model.base_url}` : ''}
                </div>
                {!model.available ? (
                  <div className="profile-reason">{model.unavailable_reason}</div>
                ) : null}
              </Card>
            </Col>
          ))}
        </Row>
      </Panel>

      <Alert
        className="settings-tip"
        type="info"
        showIcon
        message="关于真实外部 Runtime"
        description="DeepSeek Harness 和 Claude Agent 是可选的 adapter。它们需要本机命令或对应密钥才会变为可用；不可用时会在选择器中禁用，不会静默切换。"
      />
    </>
  )
}
