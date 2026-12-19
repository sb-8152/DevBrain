import { useState } from 'react'
import { Button, Card, Col, Empty, Result, Row, Segmented, Space, Spin, Tag, Typography } from 'antd'
import { SettingOutlined } from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import BdpRelationshipView from '../components/BdpRelationshipView'
import ProductTreeAdmin from '../components/ProductTreeAdmin'
import { api, apiErrorMessage } from '../api'
import { useSession } from '../session'
import { PageHeader } from '../components/ui'
import { applicationTypeLabel } from '../utils'

const TYPE_COLORS: Record<string, string> = {
  PLATFORM: 'blue',
  BUSINESS: 'green',
  CUSTOM: 'purple',
}

export default function ProductTreePage() {
  const { user } = useSession()
  const [view, setView] = useState<'cards' | 'relations'>('cards')
  const [adminOpen, setAdminOpen] = useState(false)
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['product-tree', user.region_id],
    queryFn: () => api.getProductTree(user.region_id),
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
        title="产品树加载失败"
        subTitle={apiErrorMessage(error)}
        extra={<Typography.Link onClick={() => void refetch()}>重试</Typography.Link>}
      />
    )
  }

  return (
    <>
      <PageHeader
        title="产品树与 BDP"
        subtitle={
          <>
            {data.region ? `${data.region.code} · ${data.region.name} · ` : ''}
            大区 → 应用 → 工程。平台与业务分离、业务与业务分离；定制应用通过扩展点实现医院差异。
          </>
        }
        extra={
          <Space wrap>
            <Segmented
              value={view}
              onChange={(value) => setView(value as 'cards' | 'relations')}
              options={[
                { value: 'cards', label: '卡片视图' },
                { value: 'relations', label: 'BDP 关系视图' },
              ]}
            />
            <Button icon={<SettingOutlined />} onClick={() => setAdminOpen(true)}>
              维护产品树
            </Button>
          </Space>
        }
      />
      <div className="tree-legend">
        <Tag color="blue">平台应用 · 基础能力包</Tag>
        <span className="tree-arrow">→</span>
        <Tag color="green">业务应用 · 默认功能</Tag>
        <span className="tree-arrow">→</span>
        <Tag color="purple">定制应用 · 扩展点定制</Tag>
      </div>
      {data.applications.length === 0 ? (
        <Empty description="当前大区还没有产品树" />
      ) : view === 'relations' ? (
        <BdpRelationshipView applications={data.applications} />
      ) : (
        <Row gutter={[16, 16]}>
          {data.applications.map((application) => (
            <Col xs={24} lg={12} xl={8} key={application.id}>
              <Card
                className="tree-app-card"
                title={
                  <Space size={8} wrap>
                    <span>{application.name}</span>
                    <Tag color={TYPE_COLORS[application.type] ?? 'default'}>
                      {applicationTypeLabel(application.type)}
                    </Tag>
                  </Space>
                }
              >
                <div className="tree-app-desc">{application.description}</div>
                {application.depends_on.length ? (
                  <div className="tree-block">
                    <div className="tree-block-title">依赖</div>
                    <Space size={[6, 6]} wrap>
                      {application.depends_on.map((dependency) => (
                        <Tag key={dependency.application_id} color="geekblue">
                          {dependency.application_name}
                        </Tag>
                      ))}
                    </Space>
                  </div>
                ) : null}
                {application.extension_points.length ? (
                  <div className="tree-block">
                    <div className="tree-block-title">扩展点</div>
                    {application.extension_points.map((point) => (
                      <div className="extension-point" key={point.key}>
                        <Typography.Text code>{point.key}</Typography.Text>
                        <div className="muted">{point.description}</div>
                      </div>
                    ))}
                  </div>
                ) : null}
                <div className="tree-block">
                  <div className="tree-block-title">工程（{application.projects.length}）</div>
                  <div className="project-list">
                    {application.projects.map((project) => (
                      <div className="project-row" key={project.id}>
                        <div>
                          <Typography.Text strong>{project.name}</Typography.Text>
                          <div className="muted">{project.description}</div>
                        </div>
                        <Space size={4} wrap>
                          <Tag>{project.language}</Tag>
                          <Tag color="default">{project.default_branch}</Tag>
                        </Space>
                        <div className="project-test muted">
                          测试命令：<Typography.Text code>{project.test_command}</Typography.Text>
                        </div>
                      </div>
                    ))}
                    {!application.projects.length ? (
                      <span className="muted">暂无工程</span>
                    ) : null}
                  </div>
                </div>
              </Card>
            </Col>
          ))}
        </Row>
      )}
      <ProductTreeAdmin
        open={adminOpen}
        onClose={() => setAdminOpen(false)}
        tree={data}
        regionId={user.region_id}
      />
    </>
  )
}
