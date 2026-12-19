import { useState } from 'react'
import {
  Alert,
  App as AntdApp,
  Button,
  Card,
  Collapse,
  Empty,
  Form,
  Input,
  Modal,
  Popconfirm,
  Result,
  Select,
  Space,
  Spin,
  Tag,
  Typography,
} from 'antd'
import {
  BookOutlined,
  DeleteOutlined,
  EditOutlined,
  PlusOutlined,
  SearchOutlined,
} from '@ant-design/icons'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, apiErrorMessage } from '../api'
import { useSession } from '../session'
import type { KnowledgeEntry, KnowledgeEntryPayload } from '../types'
import { PageHeader, Panel } from '../components/ui'
import {
  formatDateTime,
  knowledgeKindLabel,
} from '../utils'

const KIND_OPTIONS = [
  { value: '', label: '全部类型' },
  { value: 'REQUIREMENT_FEATURE', label: '需求功能' },
  { value: 'BUSINESS_DOC', label: '业务文档' },
  { value: 'MANUAL', label: '手工知识' },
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
  const { message } = AntdApp.useApp()
  const queryClient = useQueryClient()
  const { isRD } = useSession()
  const [input, setInput] = useState('')
  const [query, setQuery] = useState('')
  const [kind, setKind] = useState('')
  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState<KnowledgeEntry | null>(null)
  const [form] = Form.useForm<KnowledgeEntryPayload>()
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['knowledge', query, kind],
    queryFn: () => api.searchKnowledge(query, kind || null, 24),
  })

  const saveMutation = useMutation({
    mutationFn: (values: KnowledgeEntryPayload) =>
      editing
        ? api.updateKnowledgeEntry(editing.id, values)
        : api.createKnowledgeEntry(values),
    onSuccess: async () => {
      message.success(editing ? '知识条目已更新' : '知识条目已创建')
      setModalOpen(false)
      setEditing(null)
      form.resetFields()
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['knowledge'] }),
        queryClient.invalidateQueries({ queryKey: ['dashboard'] }),
      ])
    },
    onError: (err) => message.error(apiErrorMessage(err)),
  })

  const deleteMutation = useMutation({
    mutationFn: (entryId: number) => api.deleteKnowledgeEntry(entryId),
    onSuccess: async () => {
      message.success('知识条目已删除')
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['knowledge'] }),
        queryClient.invalidateQueries({ queryKey: ['dashboard'] }),
      ])
    },
    onError: (err) => message.error(apiErrorMessage(err)),
  })

  const openCreate = () => {
    setEditing(null)
    form.resetFields()
    form.setFieldsValue({ kind: 'BUSINESS_DOC' })
    setModalOpen(true)
  }
  const openEdit = (entry: KnowledgeEntry) => {
    setEditing(entry)
    form.setFieldsValue({
      title: entry.title,
      content: entry.content,
      kind: entry.kind,
    })
    setModalOpen(true)
  }
  const isEditable = (entry: KnowledgeEntry) =>
    (entry.kind === 'BUSINESS_DOC' || entry.kind === 'MANUAL') &&
    (entry.source_type === 'MANUAL' || entry.source_type === 'BUSINESS_DOC')

  return (
    <>
      <PageHeader
        title="知识库"
        subtitle="代码、业务文档、需求功能与每次确认后的阶段产物都会沉淀在这里，成为下一次需求提取的养料。"
        extra={
          isRD ? (
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
              新建知识资产
            </Button>
          ) : null
        }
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
                    <Space size={6} wrap>
                      <span className="muted">{formatDateTime(entry.created_at)}</span>
                      {isRD && isEditable(entry) ? (
                        <>
                          <Button
                            type="link"
                            size="small"
                            icon={<EditOutlined />}
                            onClick={() => openEdit(entry)}
                          >
                            编辑
                          </Button>
                          <Popconfirm
                            title="确认删除该知识资产？"
                            description="删除后将从检索索引中移除。"
                            onConfirm={() => deleteMutation.mutate(entry.id)}
                          >
                            <Button
                              type="link"
                              size="small"
                              danger
                              icon={<DeleteOutlined />}
                            >
                              删除
                            </Button>
                          </Popconfirm>
                        </>
                      ) : null}
                    </Space>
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
      <Modal
        open={modalOpen}
        title={editing ? '编辑知识资产' : '新建知识资产'}
        width={720}
        onCancel={() => {
          if (!saveMutation.isPending) {
            setModalOpen(false)
            setEditing(null)
          }
        }}
        onOk={() => form.submit()}
        okText="保存"
        confirmLoading={saveMutation.isPending}
        destroyOnClose
      >
        <Form<KnowledgeEntryPayload>
          form={form}
          layout="vertical"
          onFinish={(values) => saveMutation.mutate(values)}
        >
          <Form.Item
            label="标题"
            name="title"
            rules={[{ required: true, message: '请输入知识标题' }]}
          >
            <Input maxLength={500} />
          </Form.Item>
          <Form.Item label="类型" name="kind" rules={[{ required: true }]}>
            <Select
              options={[
                { value: 'BUSINESS_DOC', label: '业务文档' },
                { value: 'MANUAL', label: '手工知识' },
              ]}
            />
          </Form.Item>
          <Form.Item
            label="内容"
            name="content"
            rules={[{ required: true, message: '请输入知识内容' }]}
          >
            <Input.TextArea rows={10} />
          </Form.Item>
        </Form>
      </Modal>
    </>
  )
}
