import { Button, Empty, Result, Space, Spin, Table, Tag, Typography } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { PlusOutlined } from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import { api, apiErrorMessage } from '../api'
import { useSession } from '../session'
import type { InstanceSummary } from '../types'
import { PageHeader, Panel, StatusTag } from '../components/ui'
import {
  formatDateTime,
  formatDuration,
  formatTokens,
  renderRuntimeModel,
} from '../utils'

export default function InstancesPage() {
  const { isRD } = useSession()
  const navigate = useNavigate()
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['instances'],
    queryFn: api.listInstances,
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
        title="实例列表加载失败"
        subTitle={apiErrorMessage(error)}
        extra={<Button onClick={() => void refetch()}>重试</Button>}
      />
    )
  }

  const columns: ColumnsType<InstanceSummary> = [
    {
      title: '需求功能',
      dataIndex: 'feature',
      width: 300,
      render: (_, record) => (
        <Link to={`/instances/${record.id}`} className="table-primary-link">
          <Space size={6} wrap>
            <Tag color="geekblue">{record.feature.code}</Tag>
            <Typography.Text strong>{record.feature.title}</Typography.Text>
          </Space>
        </Link>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 100,
      render: (_, record) => <StatusTag status={record.status} />,
    },
    {
      title: '当前阶段',
      width: 150,
      render: (_, record) =>
        record.current_stage_title ? (
          <Tag color="blue">{record.current_stage_title}</Tag>
        ) : record.handed_to_rd ? (
          <Tag color="gold">已移交研发</Tag>
        ) : (
          <span className="muted">—</span>
        ),
    },
    {
      title: '默认 Runtime / Model',
      width: 190,
      render: (_, record) => (
        <span className="muted">{renderRuntimeModel(record.runtime_key, record.model_key)}</span>
      ),
    },
    {
      title: '累计 Tokens / 耗时',
      width: 170,
      render: (_, record) => (
        <div className="table-metric">
          <span>{formatTokens(record.totals.total_tokens)} tokens</span>
          <span className="muted">{formatDuration(record.totals.duration_ms)}</span>
        </div>
      ),
    },
    ...(isRD
      ? [
          {
            title: '分支 / 部署',
            width: 110,
            render: (_: unknown, record: InstanceSummary) => (
              <span className="muted">
                {record.branch_count ?? 0} / {record.deployment_count ?? 0}
              </span>
            ),
          } as ColumnsType<InstanceSummary>[number],
        ]
      : []),
    {
      title: '更新时间',
      width: 160,
      render: (_, record) => (
        <span className="muted">{formatDateTime(record.updated_at)}</span>
      ),
    },
    {
      title: '',
      width: 70,
      fixed: 'right',
      render: (_, record) => (
        <Button type="link" size="small" onClick={() => navigate(`/instances/${record.id}`)}>
          打开
        </Button>
      ),
    },
  ]

  return (
    <>
      <PageHeader
        title="研发大脑"
        subtitle="一个需求功能绑定一个 Brain 实例；阶段对话、代码分支和产物都挂在这个实例上。"
        extra={
          isRD ? (
            <Button type="primary" icon={<PlusOutlined />} onClick={() => navigate('/hub')}>
              从需求创建
            </Button>
          ) : undefined
        }
      />
      <Panel>
        {data.length === 0 ? (
          <Empty description="还没有 Brain 实例。到需求中心选择一条需求功能创建。" />
        ) : (
          <Table<InstanceSummary>
            rowKey="id"
            columns={columns}
            dataSource={data}
            pagination={false}
            size="middle"
            scroll={{ x: 1200 }}
          />
        )}
      </Panel>
    </>
  )
}
