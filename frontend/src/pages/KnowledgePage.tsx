import { useState } from 'react'
import { Alert, Card, Collapse, Empty, Input, Result, Select, Space, Spin, Tag, Typography } from 'antd'
import { BookOutlined, SearchOutlined } from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import { api, apiErrorMessage } from '../api'
import { PageHeader, Panel } from '../components/ui'
import {
  formatDateTime,
  formatTokens,
  knowledgeKindLabel,
} from '../utils'

const KIND_OPTIONS = [
  { value: '', label: '全部类型' },
  { value: 'REQUIREMENT_FEATURE', label: '需求功能' },
  { value: 'BUSINESS_DOC', label: '业务文档' },
  { value: 'CODE', label: '代码' },
  { value: 'REQUIREMENT_DESCRIPTION', label: '需求描述' },
  { value: 'REQUIREMENT_EXTRACTION', label: '需求提取' },
  { value: 'SOLUTION_DESIGN', label: '方案设计' },
  { value: 'CODE_DEVELOPMENT', label: '代码研发' },
  { value: 'CODE_REVIEW', label: '代码审查' },
  { value: 'TEST_PLAN', label: '测试方案' },
  { value: 'DEPLOYMENT_VERIFICATION', label: '部署验证' },
]

export default function KnowledgePage() {
  const [input, setInput] = useState('')
  const [query, setQuery] = useState('')
  const [kind, setKind] = useState('')
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['knowledge', query, kind],
    queryFn: () => api.searchKnowledge(query, kind || null, 24),
  })

  return (
    <>
      <PageHeader
        title="知识库"
        subtitle="代码、业务文档、需求功能与每次确认后的阶段产物都会沉淀在这里，成为下一次需求提取的养料。"
      />
      <Panel
        title={
          <Space size={8}>
            <BookOutlined />
            <span>组织知识检索</span>
          </Space>
        }
        extra={<span className="muted">可用于解释的检索</span>}
      >
        <div className="knowledge-toolbar">
          <Input.Search
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onSearch={(value) => setQuery(value)}
            placeholder="搜索需求、业务知识、接口、代码片段或阶段产物"
            enterButton={<SearchOutlined />}
            allowClear
            style={{ flex: 1, minWidth: 260 }}
          />
          <Select
            value={kind}
            options={KIND_OPTIONS}
            onChange={(value) => setKind(value)}
            style={{ width: 170 }}
            placeholder="知识类型"
          />
        </div>
        {isLoading ? (
          <div className="inline-loading">
            <Spin />
          </div>
        ) : isError ? (
          <Result
            status="error"
            title="知识检索失败"
            subTitle={apiErrorMessage(error)}
            extra={<Typography.Link onClick={() => void refetch()}>重试</Typography.Link>}
          />
        ) : !data || data.length === 0 ? (
          <Empty description="没有找到匹配的知识条目" />
        ) : (
          <>
            <div className="knowledge-count muted">
              找到 {data.length} 条结果
              {query.trim() ? `，查询「${query.trim()}」` : '，按最新沉淀排序'}
            </div>
            <div className="knowledge-list">
              {data.map((entry) => (
                <Card size="small" className="knowledge-card" key={entry.id}>
                  <div className="knowledge-head">
                    <Space size={8} wrap>
                      <Tag color="geekblue">{knowledgeKindLabel(entry.kind)}</Tag>
                      <Typography.Text strong>{entry.title}</Typography.Text>
                      {entry.score !== undefined ? (
                        <Tag color="purple">相关度 {entry.score.toFixed(2)}</Tag>
                      ) : null}
                    </Space>
                    <span className="muted">{formatDateTime(entry.created_at)}</span>
                  </div>
                  <div className="knowledge-source">
                    <Tag>{entry.source_type}</Tag>
                    {entry.extra?.project ? <Tag>{String(entry.extra.project)}</Tag> : null}
                    {entry.extra?.feature_code ? (
                      <Tag color="blue">{String(entry.extra.feature_code)}</Tag>
                    ) : null}
                    {entry.extra?.path ? <span className="muted">{String(entry.extra.path)}</span> : null}
                  </div>
                  <div className="knowledge-snippet">{entry.snippet}</div>
                  <Collapse
                    className="artifact-collapse"
                    items={[
                      {
                        key: 'content',
                        label: '查看完整内容',
                        children: <pre className="prompt-box">{entry.content}</pre>,
                      },
                    ]}
                  />
                </Card>
              ))}
            </div>
          </>
        )}
      </Panel>
      <Alert
        className="knowledge-tip"
        type="info"
        showIcon
        message={`知识资产共享给研发空间。一个确认后的需求功能、方案、代码或审查报告，都可能成为下一个需求的参考。`}
      />
    </>
  )
}
