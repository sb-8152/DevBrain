import { Button, Result } from 'antd'
import { Link } from 'react-router-dom'

export function ForbiddenPage() {
  return (
    <div className="status-page">
      <Result
        status="403"
        title="当前空间无权访问"
        subTitle="产品树、知识库和全局运行设置仅研发空间可用。可以切换演示身份体验双空间权限隔离。"
        extra={
          <Button type="primary">
            <Link to="/">返回工作台</Link>
          </Button>
        }
      />
    </div>
  )
}

export function NotFoundPage() {
  return (
    <div className="status-page">
      <Result
        status="404"
        title="页面不存在"
        subTitle="链接可能失效，或者这个页面还没有被创建。"
        extra={
          <Button type="primary">
            <Link to="/">返回工作台</Link>
          </Button>
        }
      />
    </div>
  )
}
