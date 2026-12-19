import { useMemo } from 'react'
import { Card, Empty, Space, Tag, Typography } from 'antd'
import type { ApplicationInfo } from '../types'
import { applicationTypeLabel } from '../utils'

const NODE_WIDTH = 240
const NODE_HEIGHT = 74
const START_Y = 74
const ROW_GAP = 24
const COLUMN_X: Record<string, number> = {
  PLATFORM: 20,
  BUSINESS: 320,
  CUSTOM: 620,
}
const TYPE_COLORS: Record<string, string> = {
  PLATFORM: '#3b82f6',
  BUSINESS: '#22c55e',
  CUSTOM: '#a855f7',
}
const TYPE_LABELS: Record<string, string> = {
  PLATFORM: '平台应用',
  BUSINESS: '业务应用',
  CUSTOM: '定制应用',
}
const COLUMN_ORDER = ['PLATFORM', 'BUSINESS', 'CUSTOM']

function truncate(value: string, length = 22): string {
  return value.length > length ? `${value.slice(0, length)}…` : value
}

interface NodePosition {
  x: number
  y: number
  application: ApplicationInfo
}

export default function BdpRelationshipView({
  applications,
}: {
  applications: ApplicationInfo[]
}) {
  const layout = useMemo(() => {
    const nodes = new Map<number, NodePosition>()
    let maxRows = 0
    for (const type of COLUMN_ORDER) {
      const listed = applications.filter((app) => app.type === type)
      maxRows = Math.max(maxRows, listed.length)
      listed.forEach((app, index) => {
        nodes.set(app.id, {
          x: COLUMN_X[type],
          y: START_Y + index * (NODE_HEIGHT + ROW_GAP),
          application: app,
        })
      })
    }
    const height = START_Y + Math.max(maxRows, 1) * (NODE_HEIGHT + ROW_GAP) + 20
    const edges: {
      source: NodePosition
      target: NodePosition
      kind: string
    }[] = []
    for (const application of applications) {
      const source = nodes.get(application.id)
      if (!source) continue
      for (const dependency of application.depends_on) {
        const target = nodes.get(dependency.application_id)
        if (target) {
          edges.push({ source, target, kind: dependency.kind })
        }
      }
    }
    return { nodes: Array.from(nodes.values()), edges, height }
  }, [applications])

  if (!applications.length) {
    return <Empty description="当前大区还没有产品树" />
  }

  const dependencies = applications.flatMap((app) =>
    app.depends_on.map((dependency) => ({
      source: app.name,
      target: dependency.application_name,
      kind: dependency.kind,
    })),
  )
  const extensionPoints = applications.flatMap((app) =>
    app.extension_points.map((extension) => ({
      application: app.name,
      key: extension.key,
      description: extension.description,
    })),
  )

  return (
    <div className="bdp-relationship">
      <Card className="tree-app-card bdp-canvas-card">
        <div className="bdp-legend">
          <Space size={[8, 8]} wrap>
            {COLUMN_ORDER.map((type) => (
              <Tag key={type} color={type === 'PLATFORM' ? 'blue' : type === 'BUSINESS' ? 'green' : 'purple'}>
                {TYPE_LABELS[type]}
              </Tag>
            ))}
            <span className="muted">箭头表示应用依赖，节点上的数字表示工程与扩展点数量</span>
          </Space>
        </div>
        <div className="bdp-canvas-scroll">
          <svg
            className="bdp-canvas"
            viewBox={`0 0 880 ${layout.height}`}
            role="img"
            aria-label="BDP 应用依赖关系图"
          >
            <defs>
              <marker
                id="bdp-arrow"
                viewBox="0 0 10 10"
                refX="9"
                refY="5"
                markerWidth="7"
                markerHeight="7"
                orient="auto-start-reverse"
              >
                <path d="M 0 0 L 10 5 L 0 10 z" fill="#94a3b8" />
              </marker>
            </defs>
            {COLUMN_ORDER.map((type) => (
              <g key={type}>
                <rect
                  x={COLUMN_X[type] - 10}
                  y={8}
                  width={NODE_WIDTH + 20}
                  height={layout.height - 16}
                  rx={18}
                  fill={type === 'PLATFORM' ? '#f8fbff' : type === 'BUSINESS' ? '#f8fdf9' : '#fbf8ff'}
                />
                <text
                  x={COLUMN_X[type] + NODE_WIDTH / 2}
                  y={48}
                  textAnchor="middle"
                  fontSize="13"
                  fontWeight="600"
                  fill={TYPE_COLORS[type]}
                >
                  {TYPE_LABELS[type]}
                </text>
              </g>
            ))}
            {layout.edges.map((edge, index) => {
              const { source, target } = edge
              let x1: number
              let y1: number
              let x2: number
              let y2: number
              if (source.x < target.x) {
                x1 = source.x + NODE_WIDTH
                y1 = source.y + NODE_HEIGHT / 2
                x2 = target.x
                y2 = target.y + NODE_HEIGHT / 2
              } else if (source.x > target.x) {
                x1 = source.x
                y1 = source.y + NODE_HEIGHT / 2
                x2 = target.x + NODE_WIDTH
                y2 = target.y + NODE_HEIGHT / 2
              } else if (source.y < target.y) {
                x1 = source.x + NODE_WIDTH / 2
                y1 = source.y + NODE_HEIGHT
                x2 = target.x + NODE_WIDTH / 2
                y2 = target.y
              } else {
                x1 = source.x + NODE_WIDTH / 2
                y1 = source.y
                x2 = target.x + NODE_WIDTH / 2
                y2 = target.y + NODE_HEIGHT
              }
              const cx = (x1 + x2) / 2
              const cy = (y1 + y2) / 2
              const path =
                source.x === target.x
                  ? `M ${x1} ${y1} C ${x1} ${cy}, ${x2} ${cy}, ${x2} ${y2}`
                  : `M ${x1} ${y1} C ${cx} ${y1}, ${cx} ${y2}, ${x2} ${y2}`
              return (
                <path
                  key={`${source.application.id}-${target.application.id}-${index}`}
                  d={path}
                  fill="none"
                  stroke="#94a3b8"
                  strokeWidth="1.4"
                  strokeDasharray={edge.kind === 'DEPENDS_ON' ? undefined : '4 4'}
                  markerEnd="url(#bdp-arrow)"
                >
                  <title>
                    {source.application.name} → {target.application.name}（{edge.kind}）
                  </title>
                </path>
              )
            })}
            {layout.nodes.map(({ x, y, application }) => {
              const color = TYPE_COLORS[application.type] ?? '#64748b'
              return (
                <g key={application.id}>
                  <title>{`${application.name}\n${application.description}`}</title>
                  <rect
                    x={x}
                    y={y}
                    width={NODE_WIDTH}
                    height={NODE_HEIGHT}
                    rx={14}
                    fill="#ffffff"
                    stroke={color}
                    strokeOpacity={0.35}
                  />
                  <rect x={x} y={y} width={6} height={NODE_HEIGHT} rx={3} fill={color} />
                  <text x={x + 20} y={y + 28} fontSize="13" fontWeight="600" fill="#0f172a">
                    {truncate(application.name)}
                  </text>
                  <text x={x + 20} y={y + 50} fontSize="11" fill="#64748b">
                    {applicationTypeLabel(application.type)} · {application.projects.length} 工程 ·{' '}
                    {application.extension_points.length} 扩展点
                  </text>
                </g>
              )
            })}
          </svg>
        </div>
      </Card>
      <div className="bdp-detail-grid">
        <Card size="small" title={`应用依赖（${dependencies.length}）`}>
          {dependencies.length ? (
            <Space size={[6, 6]} wrap>
              {dependencies.map((item, index) => (
                <Tag key={`${item.source}-${item.target}-${index}`} color="geekblue">
                  {item.source} → {item.target}
                  {item.kind && item.kind !== 'DEPENDS_ON' ? ` · ${item.kind}` : ''}
                </Tag>
              ))}
            </Space>
          ) : (
            <Typography.Text className="muted">暂无应用依赖</Typography.Text>
          )}
        </Card>
        <Card size="small" title={`扩展点（${extensionPoints.length}）`}>
          {extensionPoints.length ? (
            <Space direction="vertical" size={8} style={{ width: '100%' }}>
              {extensionPoints.map((item) => (
                <div key={`${item.application}-${item.key}`}>
                  <Space size={6} wrap>
                    <Tag color="purple">{item.application}</Tag>
                    <Typography.Text code>{item.key}</Typography.Text>
                  </Space>
                  <div className="muted">{item.description}</div>
                </div>
              ))}
            </Space>
          ) : (
            <Typography.Text className="muted">暂无扩展点</Typography.Text>
          )}
        </Card>
      </div>
    </div>
  )
}
