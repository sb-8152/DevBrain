import { Component, type ReactNode } from 'react'
import { Button, Result } from 'antd'
import { Route, Routes } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { SessionProvider, useSession } from './session'
import { ForbiddenPage, NotFoundPage } from './pages/StatusPages'
import DashboardPage from './pages/DashboardPage'
import HubListPage from './pages/HubListPage'
import HubDetailPage from './pages/HubDetailPage'
import InstancesPage from './pages/InstancesPage'
import WorkspacePage from './pages/WorkspacePage'
import ProductTreePage from './pages/ProductTreePage'
import KnowledgePage from './pages/KnowledgePage'
import SettingsPage from './pages/SettingsPage'

class AppErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state: { error: Error | null } = { error: null }

  static getDerivedStateFromError(error: Error) {
    return { error }
  }

  render() {
    if (this.state.error) {
      return (
        <Result
          status="error"
          title="页面出现异常"
          subTitle={this.state.error.message}
          extra={
            <Button type="primary" onClick={() => window.location.reload()}>
              刷新页面
            </Button>
          }
        />
      )
    }
    return this.props.children
  }
}

function RequireRD({ children }: { children: ReactNode }) {
  const { isRD } = useSession()
  if (!isRD) return <ForbiddenPage />
  return <>{children}</>
}

export default function App() {
  return (
    <AppErrorBoundary>
      <SessionProvider>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<DashboardPage />} />
            <Route path="hub" element={<HubListPage />} />
            <Route path="hub/:featureId" element={<HubDetailPage />} />
            <Route path="instances" element={<InstancesPage />} />
            <Route path="instances/:instanceId" element={<WorkspacePage />} />
            <Route
              path="product-tree"
              element={
                <RequireRD>
                  <ProductTreePage />
                </RequireRD>
              }
            />
            <Route
              path="knowledge"
              element={
                <RequireRD>
                  <KnowledgePage />
                </RequireRD>
              }
            />
            <Route
              path="settings"
              element={
                <RequireRD>
                  <SettingsPage />
                </RequireRD>
              }
            />
            <Route path="403" element={<ForbiddenPage />} />
            <Route path="404" element={<NotFoundPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </SessionProvider>
    </AppErrorBoundary>
  )
}
