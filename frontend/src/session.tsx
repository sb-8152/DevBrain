import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { Button, Result, Spin } from 'antd'
import { ThunderboltOutlined } from '@ant-design/icons'
import { useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { api, apiErrorMessage, setApiUser } from './api'
import type { User } from './types'

interface SessionValue {
  users: User[]
  user: User
  loading: boolean
  isRD: boolean
  isDelivery: boolean
  switchUser: (name: string) => void
  refresh: () => void
}

const SessionContext = createContext<SessionValue | undefined>(undefined)

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const initialName = useRef(localStorage.getItem('devbrain.user') || 'dev')
  const [users, setUsers] = useState<User[]>([])
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async (name: string) => {
    setLoading(true)
    setError(null)
    try {
      const list = await api.listUsers()
      const found =
        list.find((item) => item.name === name) ??
        list.find((item) => item.name === 'dev') ??
        list[0]
      if (!found) {
        throw new Error('后端没有演示用户，请确认演示数据已成功初始化。')
      }
      setApiUser(found.name)
      localStorage.setItem('devbrain.user', found.name)
      initialName.current = found.name
      const me = await api.getMe()
      setUsers(list)
      setUser(me)
    } catch (err) {
      setError(apiErrorMessage(err))
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load(initialName.current)
  }, [load])

  const switchUser = (name: string) => {
    if (user?.name === name) return
    initialName.current = name
    localStorage.setItem('devbrain.user', name)
    queryClient.clear()
    navigate('/')
    void load(name)
  }

  const refresh = () => {
    void load(initialName.current)
  }

  const value = useMemo<SessionValue | null>(() => {
    if (!user) return null
    return {
      users,
      user,
      loading,
      isRD: user.space_kind === 'RD',
      isDelivery: user.space_kind === 'DELIVERY',
      switchUser,
      refresh,
    }
  }, [users, user, loading])

  if (loading || !value) {
    if (error) {
      return (
        <div className="splash">
          <Result
            status="error"
            title="无法连接 DevBrain 后端"
            subTitle={error}
            extra={
              <Button type="primary" onClick={refresh}>
                重试
              </Button>
            }
          />
        </div>
      )
    }
    return (
      <div className="splash">
        <div className="splash-card">
          <div className="splash-logo">
            <ThunderboltOutlined />
          </div>
          <h1>DevBrain</h1>
          <p>正在连接研发智能体操作系统…</p>
          <Spin size="large" />
        </div>
      </div>
    )
  }

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}

export function useSession(): SessionValue {
  const value = useContext(SessionContext)
  if (!value) {
    throw new Error('useSession must be used inside SessionProvider')
  }
  return value
}
