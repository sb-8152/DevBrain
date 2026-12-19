import { useState } from 'react'
import {
  Alert,
  App as AntdApp,
  Button,
  Col,
  Empty,
  Form,
  Input,
  Modal,
  Result,
  Row,
  Space,
  Spin,
  Tabs,
  Tag,
  Typography,
} from 'antd'
import { ArrowRightOutlined, EditOutlined, RobotOutlined } from '@ant-design/icons'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, apiErrorMessage } from '../api'
import { useSession } from '../session'
import type { Feature, FeaturePatchRequest, Writeback } from '../types'
import {
  EmptyBlock,
  MarkdownView,
  PageHeader,
  Panel,
  SimilarRequirements,
  StatusTag,
} from '../components/ui'
import {
  ProductReferenceSelect,
  ProductReferenceTags,
  SimilarSuggestions,
} from '../components/RequirementContext'
import {
  formatDateTime,
  formatDuration,
  formatTokens,
  isFullWriteback,
  renderRuntimeModel,
} from '../utils'

function WritebackPanel({ writeback }: { writeback: Writeback }) {
  const configs = writeback.required_config ?? []
  return (
    <Panel
      className="writeback-panel"
      title={
        <Space size={8}>
          <span>Requirement Hub 回填</span>
          <Tag color="green">自动回填</Tag>
        </Space>
      }
      extra={
        <Space size={8} wrap className="muted">
          <span>Tokens {formatTokens(writeback.token_total)}</span>
          <span>·</span>
          <span>耗时 {formatDuration(writeback.duration_ms)}</span>
          <span>·</span>
          <span>更新于 {formatDateTime(writeback.updated_at)}</span>
        </Space>
      }
    >
      <Tabs
        items={[
          {
            key: 'process',
            label: '研发过程',
            children: writeback.process_md ? (
              <MarkdownView content={writeback.process_md} />
            ) : (
              <Empty description="还没有研发过程记录" />
            ),
          },
          {
            key: 'changes',
            label: '代码改动',
            children: writeback.changes_md ? (
              <MarkdownView content={writeback.changes_md} />
            ) : (
              <Empty description="还没有代码改动记录" />
            ),
          },
          {
            key: 'config',
            label: `待交付配置 ${configs.length ? `(${configs.length})` : ''}`,
            children: configs.length ? (
              <div className="config-list">
                {configs.map((item, index) => (
                  <div className="config-item" key={`${item.key}-${index}`}>
                    <div className="config-item-head">
                      <Typography.Text code>{item.key}</Typography.Text>
                      <Space size={6} wrap>
                        {item.type ? <Tag>{item.type}</Tag> : null}
                        {item.required !== undefined ? (
                          <Tag color={item.required ? 'gold' : 'default'}>
                            {item.required ? '必填' : '可选'}
                          </Tag>
                        ) : null}
                        {item.owner ? <Tag color="purple">负责：{item.owner}</Tag> : null}
                      </Space>
                    </div>
                    <div className="muted">{item.description ?? ''}</div>
                  </div>
                ))}
              </div>
            ) : (
              <Empty description="没有待交付配置项" />
            ),
          },
        ]}
      />
    </Panel>
  )
}

export default function HubDetailPage() {
  const { featureId: featureIdParam } = useParams<{ featureId: string }>()
  const featureId = Number(featureIdParam)
  const { message } = AntdApp.useApp()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { isDelivery, isRD } = useSession()
  const [editOpen, setEditOpen] = useState(false)
  const [editForm] = Form.useForm<FeaturePatchRequest>()
  const editTitle = Form.useWatch('title', editForm) ?? ''
  const editDescription = Form.useWatch('description', editForm) ?? ''

  const { data: feature, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['feature', featureId],
    queryFn: () => api.getFeature(featureId),
    enabled: Number.isFinite(featureId),
  })

  const createBrainMutation = useMutation({
    mutationFn: () => api.createBrain(featureId),
    onSuccess: async (instance) => {
      message.success('研发大脑实例已创建')
      await queryClient.invalidateQueries({ queryKey: ['feature', featureId] })
      await queryClient.invalidateQueries({ queryKey: ['features'] })
      await queryClient.invalidateQueries({ queryKey: ['instances'] })
      await queryClient.invalidateQueries({ queryKey: ['dashboard'] })
      navigate(`/instances/${instance.id}`)
    },
    onError: (err) => {
      message.error(apiErrorMessage(err))
    },
  })

  const patchMutation = useMutation({
    mutationFn: (payload: FeaturePatchRequest) => api.patchFeature(featureId, payload),
    onSuccess: async (updated: Feature) => {
      message.success('需求功能已更新')
      setEditOpen(false)
      editForm.resetFields()
      queryClient.setQueryData(['feature', featureId], updated)
      await queryClient.invalidateQueries({ queryKey: ['features'] })
      await queryClient.invalidateQueries({ queryKey: ['dashboard'] })
    },
    onError: (err) => {
      message.error(apiErrorMessage(err))
    },
  })

  if (!Number.isFinite(featureId)) {
    return <Result status="404" title="需求功能不存在" />
  }
  if (isLoading) {
    return (
      <div className="page-loading">
        <Spin size="large" />
      </div>
    )
  }
  if (isError || !feature) {
    return (
      <Result
        status="error"
        title="需求功能加载失败"
        subTitle={apiErrorMessage(error)}
        extra={<Button onClick={() => void refetch()}>重试</Button>}
      />
    )
  }

  const instance = feature.instance
  const writeback = isFullWriteback(feature.writeback) ? feature.writeback : null
  const openEdit = () => {
    editForm.setFieldsValue({
      title: feature.title,
      description: feature.description,
      product_refs: feature.product_refs,
    })
    setEditOpen(true)
  }

  const extraButtons = instance ? (
    <Button
      type="primary"
      icon={<ArrowRightOutlined />}
      onClick={() => navigate(`/instances/${instance.id}`)}
    >
      {isRD ? '进入研发大脑' : '查看进度'}
    </Button>
  ) : isRD ? (
    <Button
      type="primary"
      icon={<RobotOutlined />}
      loading={createBrainMutation.isPending}
      onClick={() => createBrainMutation.mutate()}
    >
      创建研发大脑
    </Button>
  ) : isDelivery ? (
    <Button icon={<EditOutlined />} onClick={openEdit}>
      编辑需求
    </Button>
  ) : null

  return (
    <>
      <PageHeader
        title={
          <Space size={10} wrap>
            <Tag color="geekblue">{feature.code}</Tag>
            <span>{feature.title}</span>
          </Space>
        }
        tags={<StatusTag status={feature.status} />}
        subtitle={`由 ${feature.created_by?.display_name ?? '—'} 创建 · 更新于 ${formatDateTime(
          feature.updated_at,
        )}`}
        extra={extraButtons}
      />

      <Row gutter={[16, 16]}>
        <Col xs={24} xl={11}>
          <Panel title="需求描述">
            {feature.description ? (
              <MarkdownView content={feature.description} />
            ) : (
              <EmptyBlock description="暂无需求描述" />
            )}
          </Panel>
          <Panel
            title="产品树引用"
            extra={<span className="muted">{feature.product_refs.length} 项</span>}
          >
            <ProductReferenceTags references={feature.product_refs} />
          </Panel>
          <Panel
            className="similar-panel"
            title="相似需求"
            extra={<span className="muted">{feature.similar_requirements.length} 条</span>}
          >
            <div className="similar-hint">
              从历史需求、业务知识与已确认产物中检索，帮助判断需求边界和潜在复用。
            </div>
            <SimilarRequirements items={feature.similar_requirements} />
          </Panel>
        </Col>
        <Col xs={24} xl={13}>
          <Panel
            title={
              <Space size={8}>
                <RobotOutlined />
                <span>研发大脑实例</span>
              </Space>
            }
          >
            {instance ? (
              <>
                <Space direction="vertical" size={14} style={{ width: '100%' }}>
                  <div className="instance-brief-grid">
                    <div>
                      <div className="kv-label">实例状态</div>
                      <StatusTag status={instance.status} />
                    </div>
                    <div>
                      <div className="kv-label">当前阶段</div>
                      <div>
                        {instance.current_stage_title ? (
                          <Tag color="blue">{instance.current_stage_title}</Tag>
                        ) : instance.handed_to_rd ? (
                          <Tag color="gold">已移交研发</Tag>
                        ) : (
                          <span className="muted">—</span>
                        )}
                      </div>
                    </div>
                    <div>
                      <div className="kv-label">默认 Runtime / Model</div>
                      <div>{renderRuntimeModel(instance.runtime_key, instance.model_key)}</div>
                    </div>
                    <div>
                      <div className="kv-label">创建 / 更新</div>
                      <div className="muted">
                        {formatDateTime(instance.created_at)} / {formatDateTime(instance.updated_at)}
                      </div>
                    </div>
                  </div>
                  <Space wrap>
                    <Link to={`/instances/${instance.id}`}>
                      <Button type="primary">
                        {isRD ? '打开 Brain 工作区' : '查看前两个阶段'}
                      </Button>
                    </Link>
                  </Space>
                </Space>
              </>
            ) : isRD ? (
              <EmptyBlock
                description="还没有研发大脑实例。创建后，交付负责需求描述与需求提取，研发负责方案到部署。"
                action={
                  <Button
                    type="primary"
                    loading={createBrainMutation.isPending}
                    onClick={() => createBrainMutation.mutate()}
                  >
                    创建研发大脑
                  </Button>
                }
              />
            ) : (
              <Alert
                type="info"
                showIcon
                message="等待研发空间创建 Brain 实例"
                description="实例创建后，交付仍只负责需求描述与需求提取；后续方案、代码、审查和部署由研发空间处理。"
              />
            )}
          </Panel>
        </Col>
      </Row>

      {writeback ? (
        <WritebackPanel writeback={writeback} />
      ) : (
        <Panel className="writeback-panel" title="Requirement Hub 回填">
          <Empty description="尚未产生回填。阶段确认后，研发过程、代码改动、耗时、Tokens 与待交付配置会出现在这里。" />
        </Panel>
      )}

      <Modal
        open={editOpen}
        title="编辑需求功能"
        width={760}
        styles={{ body: { maxHeight: '68vh', overflowY: 'auto' } }}
        onCancel={() => {
          if (!patchMutation.isPending) {
            setEditOpen(false)
            editForm.resetFields()
          }
        }}
        maskClosable={!patchMutation.isPending}
        closable={!patchMutation.isPending}
        destroyOnClose
        footer={
          <Space>
            <Button
              onClick={() => {
                setEditOpen(false)
                editForm.resetFields()
              }}
              disabled={patchMutation.isPending}
            >
              取消
            </Button>
            <Button
              type="primary"
              loading={patchMutation.isPending}
              onClick={() => editForm.submit()}
            >
              保存
            </Button>
          </Space>
        }
      >
        <Form<FeaturePatchRequest>
          form={editForm}
          layout="vertical"
          onFinish={(values) => patchMutation.mutate(values)}
        >
          <Alert
            className="dialog-alert"
            type="info"
            showIcon
            message="创建 Brain 实例后，请在 Brain 工作区的需求描述阶段修改。"
          />
          <Form.Item
            label="需求标题"
            name="title"
            rules={[{ required: true, message: '请输入需求标题' }]}
          >
            <Input maxLength={200} />
          </Form.Item>
          <Form.Item label="需求描述" name="description">
            <Input.TextArea rows={8} maxLength={4000} />
          </Form.Item>
          <Form.Item
            label="引用产品树"
            name="product_refs"
            extra="选择相关应用、工程或扩展点，会作为结构化上下文传给后续需求提取与方案设计。"
          >
            <ProductReferenceSelect />
          </Form.Item>
          <Form.Item label="相似需求建议" tooltip="输入标题或描述后实时检索历史需求">
            <div className="similar-live-box">
              <SimilarSuggestions
                text={`${editTitle}\n${editDescription}`}
                excludeFeatureCode={feature.code}
                limit={4}
              />
            </div>
          </Form.Item>
        </Form>
      </Modal>
    </>
  )
}
