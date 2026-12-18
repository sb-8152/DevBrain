import { useMemo, useState } from 'react'
import { Button, Layout, Menu, Select, Space, Tag, Tooltip } from 'antd'
import type { MenuProps } from 'antd'
import {
  ApartmentOutlined,
  BookOutlined,
  DashboardOutlined,
  FileTextOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  RobotOutlined,
  SettingOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useSession } from '../session'
import { renderRuntimeModel } from '../utils'
import { SpaceTag } from './ui'

const { Sider, Header, Content } = Layout

function resolveMenuKey(pathname: string): string {
  if (pathname === '/') return '/'
  for (const prefix of ['/hub', '/instances', '/product-tree', '/knowledge', '/settings']) {
    if (pathname.startsWith(prefix)) return prefix
  }
  return ''
}

function DefaultRuntimeBadge({ isRD }: { isRD: boolean }) {
  const { data } = useQuery({
    queryKey: ['runtime-settings'],
    queryFn: api.getRuntimeSettings,
  })
  if (!data) return null
  const label = renderRuntimeModel(data.runtime_key, data.model_key)
  const badge = (
    <Tag icon={<ThunderboltOutlined />} color="geekblue" className="runtime-badge">
      {label}
    </Tag>
  )
  return (
    <Tooltip title={isRD ? '全局默认 Runtime / Model，点击进入设置' : '全局默认 Runtime / Model'}>
      {isRD ? (
        <Link to="/settings" className="runtime-badge-link">
          {badge}
        </Link>
      ) : (
        badge
      )}
    </Tooltip>
  )
}

export function AppShell() {
  const { user, users, switchUser, isRD } = useSession()
  const navigate = useNavigate()
  const location = useLocation()
  const [collapsed, setCollapsed] = useState(false)
  const selectedKey = resolveMenuKey(location.pathname)

  const items = useMemo<MenuProps['items']>(() => {
    const base: MenuProps['items'] = [
      { key: '/', icon: <DashboardOutlined />, label: '工作台' },
      { key: '/hub', icon: <FileTextOutlined />, label: '需求中心' },
      { key: '/instances', icon: <RobotOutlined />, label: '研发大脑' },
    ]
    if (isRD) {
      base.push(
        { type: 'divider' },
        { key: '/product-tree', icon: <ApartmentOutlined />, label: '产品树' },
        { key: '/knowledge', icon: <BookOutlined />, label: '知识库' },
        { type: 'divider' },
        { key: '/settings', icon: <SettingOutlined />, label: 'Runtime 设置' },
      )
    }
    return base
  }, [isRD])

  const userOptions = users.map((item) => ({
    value: item.name,
    label: `${item.display_name} · ${item.space_name}`,
  }))

  return (
    <Layout className="app-layout">
      <Sider
        className="app-sider"
        width={236}
        collapsed={collapsed}
        onBreakpoint={(broken) => setCollapsed(broken)}
        trigger={null}
        breakpoint="lg"
        collapsedWidth={0}
      >
        <div className="brand">
          <div className="brand-logo">
            <ThunderboltOutlined />
          </div>
          <div>
            <div className="brand-name">DevBrain</div>
            <div className="brand-sub">Agent-native R&amp;D OS</div>
          </div>
        </div>
        <Menu
          className="app-menu"
          theme="dark"
          mode="inline"
          selectedKeys={selectedKey ? [selectedKey] : []}
          items={items}
          onClick={({ key }) => {
            navigate(key)
            if (window.innerWidth < 992) setCollapsed(true)
          }}
        />
        <div className="sider-footer">
          <div className="sider-footer-title">把需求变成可审、可追、可复用的工程能力</div>
          <div className="sider-footer-meta">v1.0.0 · clean-room demo</div>
        </div>
      </Sider>
      <Layout className="app-main">
        <Header className="app-header">
          <Space size={10} className="header-left">
            <Button
              type="text"
              className="header-collapse-btn"
              icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
              onClick={() => setCollapsed((value) => !value)}
              aria-label="切换导航栏"
            />
            <SpaceTag space={user.space_kind} />
          </Space>
          <Space size={12} wrap className="header-right">
            <DefaultRuntimeBadge isRD={isRD} />
            <Tooltip title="演示身份：切换后体验双空间权限隔离">
              <Space size={6} className="user-switcher">
                <span className="header-label">演示身份</span>
                <Select
                  value={user.name}
                  onChange={switchUser}
                  options={userOptions}
                  style={{ width: 210 }}
                  popupMatchSelectWidth={false}
                />
              </Space>
            </Tooltip>
          </Space>
        </Header>
        <Content className="app-content">
          <div className="page">
            <Outlet />
          </div>
        </Content>
      </Layout>
    </Layout>
  )
}
