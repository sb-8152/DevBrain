import { useEffect, useState } from 'react'
import {
  Alert,
  App as AntdApp,
  Button,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
  Typography,
} from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { DeleteOutlined, EditOutlined, PlusOutlined } from '@ant-design/icons'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api, apiErrorMessage } from '../api'
import type {
  ApplicationPayload,
  DependencyPayload,
  ExtensionPointPayload,
  ProductTree,
  ProjectPayload,
} from '../types'
import { applicationTypeLabel } from '../utils'

type AnyRecord = Record<string, any>
type AdminKind = 'application' | 'project' | 'extension' | 'dependency'

interface SaveRequest {
  kind: AdminKind
  editing: AnyRecord | null
  values: AnyRecord
}

interface DeleteRequest {
  kind: AdminKind
  id: number
}

export default function ProductTreeAdmin({
  open,
  onClose,
  tree,
  regionId,
}: {
  open: boolean
  onClose: () => void
  tree: ProductTree
  regionId: number
}) {
  const { message } = AntdApp.useApp()
  const queryClient = useQueryClient()
  const [tab, setTab] = useState('applications')
  const [modalKind, setModalKind] = useState<AdminKind | null>(null)
  const [editing, setEditing] = useState<AnyRecord | null>(null)
  const [modalOpen, setModalOpen] = useState(false)
  const [form] = Form.useForm<AnyRecord>()

  const applications = tree.applications
  const projects = applications.flatMap((application) =>
    application.projects.map((project) => ({
      ...project,
      application_name: application.name,
      application_type: application.type,
    })),
  )
  const extensions = applications.flatMap((application) =>
    application.extension_points.map((extension) => ({
      ...extension,
      application_name: application.name,
      application_type: application.type,
    })),
  )
  const dependencies = applications.flatMap((application) =>
    application.depends_on.map((dependency) => ({
      ...dependency,
      source_application_id: application.id,
      source_application_name: application.name,
    })),
  )
  const firstApplicationId = applications[0]?.id
  const secondApplicationId = applications[1]?.id

  useEffect(() => {
    if (!modalOpen) return
    form.resetFields()
    if (modalKind === 'application') {
      form.setFieldsValue(
        editing
          ? {
              name: editing.name,
              type: editing.type,
              description: editing.description,
              sort_order: editing.sort_order ?? 0,
            }
          : { type: 'BUSINESS', description: '', sort_order: 0 },
      )
      return
    }
    if (modalKind === 'project') {
      form.setFieldsValue(
        editing
          ? {
              application_id: editing.application_id,
              name: editing.name,
              description: editing.description,
              language: editing.language,
              test_command: editing.test_command,
              default_branch: editing.default_branch,
            }
          : {
              application_id: firstApplicationId,
              description: '',
              language: 'python',
              test_command: 'pytest -q',
              default_branch: 'main',
            },
      )
      return
    }
    if (modalKind === 'extension') {
      form.setFieldsValue(
        editing
          ? {
              application_id: editing.application_id,
              key: editing.key,
              description: editing.description,
            }
          : {
              application_id: firstApplicationId,
              description: '',
            },
      )
      return
    }
    if (modalKind === 'dependency') {
      form.setFieldsValue({
        source_application_id: firstApplicationId,
        target_application_id: secondApplicationId ?? firstApplicationId,
        kind: 'DEPENDS_ON',
      })
    }
  }, [
    modalOpen,
    modalKind,
    editing,
    form,
    firstApplicationId,
    secondApplicationId,
  ])

  async function invalidateProductQueries() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['product-tree', regionId] }),
      queryClient.invalidateQueries({ queryKey: ['product-ref-options'] }),
      queryClient.invalidateQueries({ queryKey: ['features'] }),
      queryClient.invalidateQueries({ queryKey: ['feature'] }),
    ])
  }

  const saveMutation = useMutation({
    mutationFn: async ({ kind, editing, values }: SaveRequest) => {
      if (kind === 'application') {
        return editing
          ? api.updateApplication(editing.id, values as ApplicationPayload)
          : api.createApplication(values as ApplicationPayload)
      }
      if (kind === 'project') {
        return editing
          ? api.updateProject(editing.id, values as ProjectPayload)
          : api.createProject(values as ProjectPayload)
      }
      if (kind === 'extension') {
        return editing
          ? api.updateExtensionPoint(editing.id, values as ExtensionPointPayload)
          : api.createExtensionPoint(values as ExtensionPointPayload)
      }
      return api.createDependency(values as DependencyPayload)
    },
    onSuccess: async () => {
      message.success(editing ? '已更新' : '已创建')
      setModalOpen(false)
      setEditing(null)
      await invalidateProductQueries()
    },
    onError: (err) => message.error(apiErrorMessage(err)),
  })

  const deleteMutation = useMutation({
    mutationFn: async ({ kind, id }: DeleteRequest) => {
      if (kind === 'application') return api.deleteApplication(id)
      if (kind === 'project') return api.deleteProject(id)
      if (kind === 'extension') return api.deleteExtensionPoint(id)
      return api.deleteDependency(id)
    },
    onSuccess: async () => {
      message.success('已删除')
      await invalidateProductQueries()
    },
    onError: (err) => message.error(apiErrorMessage(err)),
  })

  const openCreate = (kind: AdminKind) => {
    if (kind !== 'application' && !applications.length) {
      message.warning('请先创建应用')
      return
    }
    setEditing(null)
    setModalKind(kind)
    setModalOpen(true)
  }
  const openEdit = (kind: AdminKind, record: AnyRecord) => {
    setEditing(record)
    setModalKind(kind)
    setModalOpen(true)
  }

  const actionColumn = (kind: AdminKind): ColumnsType<AnyRecord>[number] => ({
    title: '操作',
    width: 160,
    render: (_, record) => (
      <Space size={4}>
        <Button
          size="small"
          type="link"
          icon={<EditOutlined />}
          onClick={() => openEdit(kind, record)}
        >
          编辑
        </Button>
        <Popconfirm
          title="确认删除？"
          description="删除前请确认没有依赖、分支或需求引用。"
          onConfirm={() => deleteMutation.mutate({ kind, id: record.id })}
        >
          <Button size="small" type="link" danger icon={<DeleteOutlined />}>
            删除
          </Button>
        </Popconfirm>
      </Space>
    ),
  })

  const applicationColumns: ColumnsType<AnyRecord> = [
    {
      title: '应用',
      render: (_, record) => (
        <Space direction="vertical" size={2}>
          <Space size={6} wrap>
            <Typography.Text strong>{record.name}</Typography.Text>
            <Tag color={record.type === 'PLATFORM' ? 'blue' : record.type === 'BUSINESS' ? 'green' : 'purple'}>
              {applicationTypeLabel(record.type)}
            </Tag>
          </Space>
          <span className="muted">{record.description || '暂无描述'}</span>
        </Space>
      ),
    },
    { title: '排序', dataIndex: 'sort_order', width: 70 },
    {
      title: '工程',
      width: 70,
      render: (_, record) => record.projects.length,
    },
    {
      title: '扩展点',
      width: 80,
      render: (_, record) => record.extension_points.length,
    },
    actionColumn('application'),
  ]

  const projectColumns: ColumnsType<AnyRecord> = [
    {
      title: '工程',
      render: (_, record) => (
        <Space direction="vertical" size={2}>
          <Typography.Text strong>{record.name}</Typography.Text>
          <span className="muted">{record.description || '暂无描述'}</span>
        </Space>
      ),
    },
    {
      title: '所属应用',
      render: (_, record) => (
        <Tag color={record.application_type === 'PLATFORM' ? 'blue' : record.application_type === 'BUSINESS' ? 'green' : 'purple'}>
          {record.application_name}
        </Tag>
      ),
    },
    { title: '语言', dataIndex: 'language', width: 100 },
    { title: '测试命令', render: (_, record) => <Typography.Text code>{record.test_command}</Typography.Text> },
    { title: '默认分支', dataIndex: 'default_branch', width: 100 },
    actionColumn('project'),
  ]

  const extensionColumns: ColumnsType<AnyRecord> = [
    {
      title: '扩展点 key',
      render: (_, record) => <Typography.Text code>{record.key}</Typography.Text>,
    },
    {
      title: '所属应用',
      render: (_, record) => <Tag color="purple">{record.application_name}</Tag>,
    },
    { title: '说明', render: (_, record) => <span className="muted">{record.description || '—'}</span> },
    actionColumn('extension'),
  ]

  const dependencyColumns: ColumnsType<AnyRecord> = [
    { title: '来源应用', dataIndex: 'source_application_name' },
    { title: '目标应用', dataIndex: 'application_name' },
    { title: '类型', dataIndex: 'kind', width: 150 },
    {
      title: '操作',
      width: 100,
      render: (_, record) => (
        <Popconfirm
          title="确认删除该依赖？"
          onConfirm={() => deleteMutation.mutate({ kind: 'dependency', id: record.id })}
        >
          <Button size="small" type="link" danger icon={<DeleteOutlined />}>
            删除
          </Button>
        </Popconfirm>
      ),
    },
  ]

  const tableFor = (
    title: string,
    kind: AdminKind,
    columns: ColumnsType<AnyRecord>,
    rows: AnyRecord[],
  ) => (
    <div>
      <div className="admin-toolbar">
        <Button
          type="primary"
          size="small"
          icon={<PlusOutlined />}
          onClick={() => openCreate(kind)}
        >
          {title}
        </Button>
      </div>
      <Table<AnyRecord>
        rowKey="id"
        size="small"
        pagination={false}
        columns={columns}
        dataSource={rows}
        scroll={{ x: 760 }}
      />
    </div>
  )

  const modalTitle: Record<AdminKind, string> = {
    application: editing ? '编辑应用' : '新增应用',
    project: editing ? '编辑工程' : '新增工程',
    extension: editing ? '编辑扩展点' : '新增扩展点',
    dependency: '新增应用依赖',
  }

  return (
    <>
      <Drawer
        open={open}
        onClose={onClose}
        title="维护产品树"
        width={920}
        destroyOnClose
      >
        <Alert
          className="dialog-alert"
          type="info"
          showIcon
          message="产品树是研发大脑的 BDP 边界。新增工程会自动初始化一个可运行的最小 starter 仓库；工程名称创建后不可修改。"
        />
        <Tabs
          activeKey={tab}
          onChange={setTab}
          items={[
            {
              key: 'applications',
              label: `应用（${applications.length}）`,
              children: tableFor('新增应用', 'application', applicationColumns, applications),
            },
            {
              key: 'projects',
              label: `工程（${projects.length}）`,
              children: tableFor('新增工程', 'project', projectColumns, projects),
            },
            {
              key: 'extensions',
              label: `扩展点（${extensions.length}）`,
              children: tableFor('新增扩展点', 'extension', extensionColumns, extensions),
            },
            {
              key: 'dependencies',
              label: `依赖（${dependencies.length}）`,
              children: tableFor(
                '新增依赖',
                'dependency',
                dependencyColumns,
                dependencies,
              ),
            },
          ]}
        />
      </Drawer>
      <Modal
        open={modalOpen}
        title={modalKind ? modalTitle[modalKind] : ''}
        width={620}
        onCancel={() => {
          if (!saveMutation.isPending) setModalOpen(false)
        }}
        onOk={() => form.submit()}
        okText="保存"
        confirmLoading={saveMutation.isPending}
        destroyOnClose
      >
        <Form<AnyRecord>
          form={form}
          layout="vertical"
          onFinish={(values) => {
            if (!modalKind) return
            saveMutation.mutate({ kind: modalKind, editing, values })
          }}
        >
          {modalKind === 'application' ? (
            <>
              <Form.Item label="应用名称" name="name" rules={[{ required: true, message: '请输入应用名称' }]}>
                <Input maxLength={200} />
              </Form.Item>
              <Form.Item label="应用类型" name="type" rules={[{ required: true }]}>
                <Select
                  options={[
                    { value: 'PLATFORM', label: '平台应用（基础能力包）' },
                    { value: 'BUSINESS', label: '业务应用（默认功能）' },
                    { value: 'CUSTOM', label: '定制应用（医院差异）' },
                  ]}
                />
              </Form.Item>
              <Form.Item label="描述" name="description">
                <Input.TextArea rows={3} />
              </Form.Item>
              <Form.Item label="排序" name="sort_order">
                <InputNumber min={0} max={9999} />
              </Form.Item>
            </>
          ) : null}
          {modalKind === 'project' ? (
            <>
              <Form.Item label="所属应用" name="application_id" rules={[{ required: true }]}>
                <Select
                  disabled={Boolean(editing)}
                  options={applications.map((app) => ({
                    value: app.id,
                    label: app.name,
                  }))}
                />
              </Form.Item>
              <Form.Item label="工程名称" name="name" rules={[{ required: true, message: '请输入工程名称' }]}>
                <Input disabled={Boolean(editing)} maxLength={80} />
              </Form.Item>
              <Form.Item label="描述" name="description">
                <Input.TextArea rows={3} />
              </Form.Item>
              <Form.Item label="语言" name="language" rules={[{ required: true }]}>
                <Select
                  options={[
                    { value: 'python', label: 'Python' },
                    { value: 'javascript', label: 'JavaScript' },
                  ]}
                />
              </Form.Item>
              <Form.Item label="测试命令" name="test_command">
                <Input placeholder="pytest -q / node --test" />
              </Form.Item>
              <Form.Item label="默认分支" name="default_branch" rules={[{ required: true }]}>
                <Input />
              </Form.Item>
            </>
          ) : null}
          {modalKind === 'extension' ? (
            <>
              <Form.Item label="所属应用" name="application_id" rules={[{ required: true }]}>
                <Select
                  disabled={Boolean(editing)}
                  options={applications.map((app) => ({
                    value: app.id,
                    label: app.name,
                  }))}
                />
              </Form.Item>
              <Form.Item label="扩展点 key" name="key" rules={[{ required: true, message: '请输入扩展点 key' }]}>
                <Input placeholder="registration.priority_rule" />
              </Form.Item>
              <Form.Item label="说明" name="description">
                <Input.TextArea rows={3} />
              </Form.Item>
            </>
          ) : null}
          {modalKind === 'dependency' ? (
            <>
              <Form.Item label="来源应用" name="source_application_id" rules={[{ required: true }]}>
                <Select
                  options={applications.map((app) => ({
                    value: app.id,
                    label: app.name,
                  }))}
                />
              </Form.Item>
              <Form.Item label="目标应用" name="target_application_id" rules={[{ required: true }]}>
                <Select
                  options={applications.map((app) => ({
                    value: app.id,
                    label: app.name,
                  }))}
                />
              </Form.Item>
              <Form.Item label="依赖类型" name="kind" initialValue="DEPENDS_ON">
                <Input placeholder="DEPENDS_ON" />
              </Form.Item>
            </>
          ) : null}
        </Form>
      </Modal>
    </>
  )
}
