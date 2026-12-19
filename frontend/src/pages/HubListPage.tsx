import { useState } from 'react'
import {
  App as AntdApp,
  Button,
  Empty,
  Form,
  Input,
  Modal,
  Result,
  Space,
  Spin,
  Table,
  Tag,
  Tooltip,
  Typography,
} from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { PlusOutlined, ReloadOutlined } from '@ant-design/icons'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import { api, apiErrorMessage } from '../api'
import { useSession } from '../session'
import type { Feature, FeatureCreateRequest } from '../types'
import { PageHeader, Panel, StatusTag } from '../components/ui'
import {
  ProductReferenceSelect,
  SimilarSuggestions,
} from '../components/RequirementContext'
import {
  formatDuration,
  formatTokens,
  isFullWriteback,
} from '../utils'

function writebackSummary(feature: Feature): string {
  const writeback = feature.writeback
  if (!writeback) return '尚未回填'
  const configCount = isFullWriteback(writeback)
    ? writeback.required_config.length
    : writeback.required_config_count
  return `Tokens ${formatTokens(writeback.token_total)} · 耗时 ${formatDuration(
    writeback.duration_ms,
  )} · 待配置 ${configCount}`
}

export default function HubListPage() {
  const { message } = AntdApp.useApp()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { isDelivery, isRD } = useSession()
  const [createOpen, setCreateOpen] = useState(false)
  const [form] = Form.useForm<FeatureCreateRequest>()
  const watchedTitle = Form.useWatch('title', form) ?? ''
  const watchedDescription = Form.useWatch('description', form) ?? ''
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['features'],
    queryFn: api.listFeatures,
  })

  const createBrainMutation = useMutation({
    mutationFn: (featureId: number) => api.createBrain(featureId),
    onSuccess: async (instance) => {
      message.success('研发大脑实例已创建')
      await queryClient.invalidateQueries({ queryKey: ['features'] })
      await queryClient.invalidateQueries({ queryKey: ['instances'] })
      await queryClient.invalidateQueries({ queryKey: ['dashboard'] })
      navigate(`/instances/${instance.id}`)
    },
    onError: (err) => {
      message.error(apiErrorMessage(err))
    },
  })

  const createFeatureMutation = useMutation({
    mutationFn: (payload: FeatureCreateRequest) => api.createFeature(payload),
    onSuccess: async (feature) => {
      message.success(`需求功能 ${feature.code} 已创建`)
      setCreateOpen(false)
      form.resetFields()
      await queryClient.invalidateQueries({ queryKey: ['features'] })
      await queryClient.invalidateQueries({ queryKey: ['dashboard'] })
      navigate(`/hub/${feature.id}`)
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
        title="需求中心加载失败"
        subTitle={apiErrorMessage(error)}
        extra={<Button onClick={() => void refetch()}>重试</Button>}
      />
    )
  }

  const columns: ColumnsType<Feature> = [
    {
      title: '编号',
      dataIndex: 'code',
      width: 100,
      render: (_, record) => <Tag color="geekblue">{record.code}</Tag>,
    },
    {
      title: '需求功能',
      width: 330,
      render: (_, record) => (
        <div className="feature-cell">
          <Link to={`/hub/${record.id}`} className="feature-cell-title">
            {record.title}
          </Link>
          <Typography.Paragraph
            className="feature-cell-desc"
            ellipsis={{ rows: 2 }}
            title={record.description}
          >
            {record.description || '（暂无描述）'}
          </Typography.Paragraph>
        </div>
      ),
    },
    {
      title: '状态',
      width: 100,
      render: (_, record) => <StatusTag status={record.status} />,
    },
    {
      title: '研发大脑',
      width: 180,
      render: (_, record) => {
        if (record.instance) {
          return (
            <Space direction="vertical" size={4}>
              <StatusTag status={record.instance.status} />
              <Link to={`/instances/${record.instance.id}`}>
                {isRD ? '打开实例' : '查看进度'}
              </Link>
            </Space>
          )
        }
        if (isRD) {
          return (
            <Button
              size="small"
              type="primary"
              loading={
                createBrainMutation.isPending && createBrainMutation.variables === record.id
              }
              onClick={() => createBrainMutation.mutate(record.id)}
            >
              创建 Brain
            </Button>
          )
        }
        return <span className="muted">未创建</span>
      },
    },
    {
      title: '回填摘要',
      width: 250,
      render: (_, record) => <span className="muted">{writebackSummary(record)}</span>,
    },
    {
      title: '相似需求',
      width: 200,
      render: (_, record) => {
        const similar = record.similar_requirements.slice(0, 2)
        if (!similar.length) return <span className="muted">—</span>
        return (
          <Space size={[6, 6]} wrap>
            {similar.map((item) => (
              <Tooltip
                title={`${item.title} · 相似度 ${(item.similarity * 100).toFixed(0)}%`}
                key={`${record.id}-${item.feature_code}`}
              >
                <Tag color="blue">{item.feature_code}</Tag>
              </Tooltip>
            ))}
          </Space>
        )
      },
    },
    {
      title: '',
      width: 80,
      render: (_, record) => (
        <Button type="link" size="small" onClick={() => navigate(`/hub/${record.id}`)}>
          详情
        </Button>
      ),
    },
  ]

  return (
    <>
      <PageHeader
        title="需求中心"
        subtitle="交付在需求平台写需求；研发从需求功能创建 Brain 实例。历史需求也是相似推荐的养料。"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void refetch()}>
              刷新
            </Button>
            {isDelivery ? (
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={() => setCreateOpen(true)}
              >
                新建需求
              </Button>
            ) : null}
          </Space>
        }
      />
      <Panel>
        {data.length === 0 ? (
          <Empty description="还没有需求功能" />
        ) : (
          <Table<Feature>
            rowKey="id"
            columns={columns}
            dataSource={data}
            pagination={false}
            size="middle"
            scroll={{ x: 1200 }}
          />
        )}
      </Panel>
      <Modal
        open={createOpen}
        title="新建需求功能"
        width={760}
        styles={{ body: { maxHeight: '68vh', overflowY: 'auto' } }}
        onCancel={() => {
          if (!createFeatureMutation.isPending) {
            setCreateOpen(false)
            form.resetFields()
          }
        }}
        maskClosable={!createFeatureMutation.isPending}
        closable={!createFeatureMutation.isPending}
        destroyOnClose
        footer={
          <Space>
            <Button
              onClick={() => {
                setCreateOpen(false)
                form.resetFields()
              }}
              disabled={createFeatureMutation.isPending}
            >
              取消
            </Button>
            <Button
              type="primary"
              loading={createFeatureMutation.isPending}
              onClick={() => form.submit()}
            >
              创建需求
            </Button>
          </Space>
        }
      >
        <Form<FeatureCreateRequest>
          form={form}
          layout="vertical"
          onFinish={(values) => createFeatureMutation.mutate(values)}
        >
          <Form.Item
            label="需求标题"
            name="title"
            rules={[{ required: true, message: '请输入需求标题' }]}
          >
            <Input placeholder="例如：预约挂号支持复诊提醒" maxLength={200} />
          </Form.Item>
          <Form.Item
            label="需求描述"
            name="description"
            extra="可以先写一份草稿；创建 Brain 后，交付空间还可继续完善需求描述并运行需求提取。"
          >
            <Input.TextArea
              rows={6}
              placeholder="写清目标、范围和验收标准；可以引用产品树中的功能。"
              maxLength={4000}
            />
          </Form.Item>
          <Form.Item
            label="引用产品树"
            name="product_refs"
            extra="可选。选择相关应用、工程或扩展点，会作为结构化上下文传给后续需求提取与方案设计。"
          >
            <ProductReferenceSelect />
          </Form.Item>
          <Form.Item label="相似需求建议" tooltip="输入标题或描述后实时检索历史需求">
            <div className="similar-live-box">
              <SimilarSuggestions
                text={`${watchedTitle}\n${watchedDescription}`}
                limit={4}
              />
            </div>
          </Form.Item>
          <Form.Item
            label="需求编号（可选）"
            name="code"
            extra="留空会自动生成，例如 RH-1002"
          >
            <Input placeholder="RH-1002" maxLength={40} />
          </Form.Item>
        </Form>
      </Modal>
    </>
  )
}
