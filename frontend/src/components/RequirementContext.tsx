import { useEffect, useMemo, useState } from 'react'
import { Select, Space, Spin, Tag, Typography } from 'antd'
import { useQuery } from '@tanstack/react-query'
import { api, apiErrorMessage } from '../api'
import type {
  FeatureProductReference,
  ProductReferenceInput,
  ProductReferenceType,
} from '../types'
import { applicationTypeLabel, productReferenceTypeLabel } from '../utils'
import { SimilarRequirements } from './ui'

function encodeReference(reference: ProductReferenceInput): string {
  return `${reference.ref_type}:${reference.ref_id}`
}

function decodeReference(value: string): ProductReferenceInput | null {
  const [refType, rawId] = value.split(':')
  const refId = Number(rawId)
  if (!refType || !Number.isFinite(refId)) return null
  return { ref_type: refType as ProductReferenceType, ref_id: refId }
}

export function ProductReferenceSelect({
  id,
  value,
  onChange,
  disabled,
}: {
  id?: string
  value?: ProductReferenceInput[]
  onChange?: (value: ProductReferenceInput[]) => void
  disabled?: boolean
}) {
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ['product-ref-options'],
    queryFn: api.listProductRefOptions,
    staleTime: 30_000,
  })
  const options = useMemo(() => {
    if (!data) return []
    return [
      {
        label: '应用',
        options: data.applications.map((application) => ({
          value: `APPLICATION:${application.id}`,
          label: `${application.name}（${applicationTypeLabel(application.type)}）`,
        })),
      },
      {
        label: '工程',
        options: data.projects.map((project) => ({
          value: `PROJECT:${project.id}`,
          label: `${project.name}（${project.application_name}）`,
        })),
      },
      {
        label: '扩展点',
        options: data.extension_points.map((extension) => ({
          value: `EXTENSION_POINT:${extension.id}`,
          label: `${extension.key}（${extension.application_name}）`,
        })),
      },
    ].filter((group) => group.options.length > 0)
  }, [data])

  if (isLoading) {
    return <Spin size="small" />
  }
  if (isError) {
    return (
      <Typography.Text type="danger">
        产品树引用加载失败：{apiErrorMessage(error)}
      </Typography.Text>
    )
  }
  return (
    <Select
      id={id}
      mode="multiple"
      allowClear
      showSearch
      optionFilterProp="label"
      options={options}
      value={(value ?? []).map(encodeReference)}
      onChange={(keys: string[]) =>
        onChange?.(
          (keys ?? [])
            .map(decodeReference)
            .filter((item): item is ProductReferenceInput => item !== null),
        )
      }
      placeholder="选择应用、工程或扩展点（可选）"
      disabled={disabled}
      maxTagCount="responsive"
    />
  )
}

export function ProductReferenceTags({
  references,
}: {
  references: FeatureProductReference[]
}) {
  if (!references.length) {
    return <span className="muted">未显式引用产品树</span>
  }
  const colors: Record<string, string> = {
    APPLICATION: 'blue',
    PROJECT: 'geekblue',
    EXTENSION_POINT: 'purple',
  }
  return (
    <Space size={[6, 6]} wrap>
      {references.map((reference) => (
        <Tag key={reference.id} color={colors[reference.ref_type] ?? 'default'}>
          {productReferenceTypeLabel(reference.ref_type)}：{reference.label}
          {reference.parent_label ? `（${reference.parent_label}）` : ''}
        </Tag>
      ))}
    </Space>
  )
}

export function SimilarSuggestions({
  text,
  excludeFeatureCode,
  limit = 4,
}: {
  text: string
  excludeFeatureCode?: string
  limit?: number
}) {
  const [debounced, setDebounced] = useState(text)
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(text), 350)
    return () => window.clearTimeout(timer)
  }, [text])
  const queryText = debounced.trim()
  const { data, isLoading, isError, error } = useQuery({
    queryKey: [
      'similar-suggestions',
      queryText,
      excludeFeatureCode ?? '',
      limit,
    ],
    queryFn: () => api.getSimilarSuggestions(queryText, excludeFeatureCode, limit),
    enabled: queryText.length >= 2,
    staleTime: 10_000,
  })

  if (queryText.length < 2) {
    return (
      <div className="similar-hint">
        输入至少 2 个字符后，实时检索历史相似需求。
      </div>
    )
  }
  if (isLoading) {
    return (
      <div className="inline-loading">
        <Spin size="small" />
      </div>
    )
  }
  if (isError) {
    return (
      <div className="muted">相似需求建议暂不可用：{apiErrorMessage(error)}</div>
    )
  }
  return <SimilarRequirements items={data ?? []} emptyText="暂无相似需求" />
}
