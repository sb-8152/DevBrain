import type { ReactNode } from 'react'
import { Alert, Button, Card, Col, Empty, List, Result, Row, Space, Spin, Tag, Typography } from 'antd'
import {
  BookOutlined,
  ClockCircleOutlined,
  FileTextOutlined,
  RobotOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import { api, apiErrorMessage } from '../api'
import { useSession } from '../session'
import { PageHeader, Panel, StatusTag } from '../components/ui'
import {
  formatDateTime,
  formatDuration,
  formatTokens,
} from '../utils'

function StatCard({
  title,
  value,
  hint,
  icon,
  color,
}: {
  title: string
  value: string
  hint?: string
  icon: ReactNode
  color: string
}) {
  return (
    <Card className="stat-card" bordered={false}>
      <div className="stat-card-head">
        <div className="stat-icon" style={{ background: color }}>
          {icon}
        </div>
        <div className="stat-card-title">{title}</div>
      </div>
      <div className="stat-value">{value}</div>
      {hint ? <div className="stat-hint">{hint}</div> : null}
    </Card>
  )
}

export default function DashboardPage() {
  const { user, isRD } = useSession()
  const navigate = useNavigate()
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['dashboard'],
    queryFn: api.getDashboard,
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
        title="工作台数据加载失败"
        subTitle={apiErrorMessage(error)}
        extra={<Button onClick={() => void refetch()}>重试</Button>}
      />
    )
  }

  const totals = data.visible_stage_totals
  const knowledgeVisible = data.knowledge_total !== null
  const colProps = knowledgeVisible ? { xs: 12, md: 8, xl: 4 } : { xs: 12, md: 8, xl: 6 }
  const pendingPath = (instanceId: number, stage: string, runId: number) =>
    `/instances/${instanceId}?stage=${stage}&runId=${runId}`

  return (
    <>
      <PageHeader
        title="工作台"
        subtitle={`${user.space_name} · ${user.display_name}，从一屏看清待确认事项、研发大脑与组织知识资产。`}
      />

      <div className="hero">
        <div className="hero-main">
          <div className="hero-kicker">Agent-native R&amp;D OS</div>
          <h2>让数字员工与人在同一条研发链路上协作</h2>
          <p>
            从需求、方案、代码、审查到部署，每一次执行都留下可追溯的上下文、Token 与耗时。
          </p>
        </div>
        <div className="hero-side">
          <div className="hero-users">
            <Typography.Text>当前空间：{user.space_name}</Typography.Text>
          </div>
          <div className="hero-user">{user.display_name}</div>
          <div className="hero-meta">
            {isRD ? '产品树、知识库与 Runtime 设置可用' : '需求描述与需求提取由交付空间负责'}
          </div>
        </div>
      </div>

      {data.instances_total === 0 ? (
        <Alert
          className="dashboard-alert"
          type="info"
          showIcon
          message="还没有研发大脑实例"
          description={
            isRD
              ? '到需求中心选择一条需求功能并创建 Brain 实例，开始第一条需求主链路。'
              : '需求功能已经创建；由研发空间在需求中心创建 Brain 实例后，这里会出现它的进度。'
          }
          action={
            isRD ? (
              <Button type="primary" onClick={() => navigate('/hub')}>
                去需求中心
              </Button>
            ) : null
          }
        />
      ) : null}

      <Row gutter={[16, 16]} className="stat-row">
        <Col {...colProps}>
          <StatCard
            title="待确认"
            value={String(data.awaiting_confirmation)}
            hint="当前空间需要你处理的阶段对话"
            icon={<ClockCircleOutlined />}
            color="#f59e0b"
          />
        </Col>
        <Col {...colProps}>
          <StatCard
            title="研发大脑"
            value={String(data.instances_total)}
            hint={`已完成 ${data.instances_completed} 个`}
            icon={<RobotOutlined />}
            color="#4f46e5"
          />
        </Col>
        <Col {...colProps}>
          <StatCard
            title="需求功能"
            value={String(data.features_total)}
            hint={`归档 ${data.features_archived} 个`}
            icon={<FileTextOutlined />}
            color="#0ea5e9"
          />
        </Col>
        <Col {...colProps}>
          <StatCard
            title="累计执行"
            value={formatTokens(totals.total_tokens)}
            hint={`${totals.runs} 次阶段对话 · ${formatDuration(totals.duration_ms)}`}
            icon={<ThunderboltOutlined />}
            color="#8b5cf6"
          />
        </Col>
        {knowledgeVisible ? (
          <Col {...colProps}>
            <StatCard
              title="知识条目"
              value={String(data.knowledge_total)}
              hint="代码、需求与确认后的阶段产物"
              icon={<BookOutlined />}
              color="#10b981"
            />
          </Col>
        ) : null}
      </Row>

      <Row gutter={[16, 16]}>
        <Col xs={24} xl={11}>
          <Panel
            title="待确认"
            extra={<span className="muted">{data.pending_confirmations.length} 项</span>}
          >
            <List
              className="pending-list"
              dataSource={data.pending_confirmations}
              locale={{
                emptyText: (
                  <Empty
                    image={Empty.PRESENTED_IMAGE_SIMPLE}
                    description="当前空间没有待确认的对话"
                  />
                ),
              }}
              renderItem={(item) => (
                <List.Item
                  actions={[
                    <Link to={pendingPath(item.instance_id, item.stage, item.run_id)} key="go">
                      去确认
                    </Link>,
                  ]}
                >
                  <List.Item.Meta
                    title={
                      <Space size={8} wrap>
                        <Tag color="geekblue">{item.feature_code}</Tag>
                        <span>{item.feature_title}</span>
                      </Space>
                    }
                    description={
                      <Space size={8} wrap>
                        <Tag>{item.stage_title}</Tag>
                        <span>第 {item.run_no} 次对话</span>
                        <span className="muted">{formatDateTime(item.started_at)}</span>
                      </Space>
                    }
                  />
                </List.Item>
              )}
            />
          </Panel>
        </Col>
        <Col xs={24} xl={13}>
          <Panel title="最近的研发大脑" extra={<Link to="/instances">全部实例</Link>}>
            <List
              dataSource={data.recent_instances}
              locale={{
                emptyText: (
                  <Empty
                    image={Empty.PRESENTED_IMAGE_SIMPLE}
                    description="还没有实例，去需求中心创建第一个"
                  />
                ),
              }}
              renderItem={(item) => (
                <List.Item
                  actions={[
                    <Link to={`/instances/${item.id}`} key="open">
                      打开
                    </Link>,
                  ]}
                >
                  <List.Item.Meta
                    title={
                      <Space size={8} wrap>
                        <Tag color="geekblue">{item.feature.code}</Tag>
                        <Link to={`/instances/${item.id}`}>{item.feature.title}</Link>
                      </Space>
                    }
                    description={
                      <Space size={8} wrap>
                        <StatusTag status={item.status} />
                        <span>
                          {item.current_stage_title ??
                            (item.handed_to_rd ? '已移交研发' : '—')}
                        </span>
                        <span className="muted">
                          Tokens {formatTokens(item.totals.total_tokens)} ·
                          {' '}
                          {formatDuration(item.totals.duration_ms)}
                        </span>
                      </Space>
                    }
                  />
                </List.Item>
              )}
            />
          </Panel>
        </Col>
      </Row>
    </>
  )
}
