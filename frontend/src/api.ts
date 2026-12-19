import type {
  ApplicationPayload,
  DependencyPayload,
  ExtensionPointPayload,
  KnowledgeEntryPayload,
  ProductReferenceOptions,
  ProjectPayload,
  SimilarRequirement,
  ConfirmRequest,
  ConfirmResponse,
  DashboardData,
  Feature,
  FeatureCreateRequest,
  FeaturePatchRequest,
  InstanceDetail,
  InstanceSettingsRequest,
  InstanceSummary,
  KnowledgeEntry,
  ModelProfile,
  ProductTree,
  RuntimeModelRequest,
  RuntimeProfile,
  RuntimeSettings,
  StageRunDetail,
  StageRunRequest,
  User,
  BranchInfo,
  DeploymentInfo,
  Writeback,
} from './types'

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '/api').replace(/\/$/, '')
let apiUser = 'dev'

export class ApiError extends Error {
  status: number
  body: unknown

  constructor(message: string, status: number, body: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }
}

export function setApiUser(name: string): void {
  apiUser = name
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
    'X-User': apiUser,
    ...(options.headers as Record<string, string> | undefined),
  }
  if (options.body) {
    headers['Content-Type'] = 'application/json'
  }
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, { ...options, headers })
  } catch (error) {
    throw new ApiError(
      `无法连接后端：${error instanceof Error ? error.message : '网络错误'}`,
      0,
      null,
    )
  }
  const text = await response.text()
  let body: unknown = null
  if (text) {
    try {
      body = JSON.parse(text)
    } catch {
      body = text
    }
  }
  if (!response.ok) {
    const detail =
      body && typeof body === 'object' && 'detail' in body
        ? (body as { detail: unknown }).detail
        : null
    let message = `请求失败（HTTP ${response.status}）`
    if (typeof detail === 'string') {
      message = detail
    } else if (detail !== null && detail !== undefined) {
      message = JSON.stringify(detail)
    } else if (typeof body === 'string' && body.trim()) {
      message = body.slice(0, 500)
    }
    throw new ApiError(message, response.status, body)
  }
  return body as T
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  body: JSON.stringify(body),
})

export const api = {
  listUsers: () => request<User[]>('/users'),
  getMe: () => request<User>('/me'),
  getDashboard: () => request<DashboardData>('/dashboard'),

  listFeatures: () => request<Feature[]>('/requirement-hub/features'),
  getFeature: (featureId: number) => request<Feature>(`/requirement-hub/features/${featureId}`),
  createFeature: (payload: FeatureCreateRequest) =>
    request<Feature>('/requirement-hub/features', json(payload)),
  patchFeature: (featureId: number, payload: FeaturePatchRequest) =>
    request<Feature>(`/requirement-hub/features/${featureId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  createBrain: (featureId: number) =>
    request<InstanceDetail>(`/requirement-hub/features/${featureId}/brain`, {
      method: 'POST',
    }),
  getWriteback: (featureId: number) =>
    request<Writeback>(`/requirement-hub/features/${featureId}/writeback`),
  listProductRefOptions: () =>
    request<ProductReferenceOptions>('/requirement-hub/product-ref-options'),
  getSimilarSuggestions: (
    q: string,
    excludeFeatureCode?: string,
    limit = 5,
  ) => {
    const params = new URLSearchParams()
    params.set('q', q)
    if (excludeFeatureCode) params.set('exclude_feature_code', excludeFeatureCode)
    params.set('limit', String(limit))
    return request<SimilarRequirement[]>(
      `/requirement-hub/similar-suggestions?${params.toString()}`,
    )
  },

  listInstances: () => request<InstanceSummary[]>('/instances'),
  getInstance: (instanceId: number) => request<InstanceDetail>(`/instances/${instanceId}`),
  updateRequirementDescription: (instanceId: number, content: string) =>
    request<InstanceDetail>(`/instances/${instanceId}/requirement-description`, {
      method: 'PUT',
      body: JSON.stringify({ content }),
    }),
  updateInstanceSettings: (instanceId: number, payload: InstanceSettingsRequest) =>
    request<InstanceSummary>(`/instances/${instanceId}/settings`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  runStage: (instanceId: number, stage: string, payload: StageRunRequest) =>
    request<StageRunDetail>(`/instances/${instanceId}/stages/${stage}/runs`, json(payload)),
  listBranches: (instanceId: number) => request<BranchInfo[]>(`/instances/${instanceId}/branches`),
  listDeployments: (instanceId: number) =>
    request<DeploymentInfo[]>(`/instances/${instanceId}/deployments`),

  getRun: (runId: number) => request<StageRunDetail>(`/stage-runs/${runId}`),
  confirmRun: (runId: number, payload: ConfirmRequest) =>
    request<ConfirmResponse>(`/stage-runs/${runId}/confirm`, json(payload)),
  rejectRun: (runId: number, comment: string) =>
    request<StageRunDetail>(`/stage-runs/${runId}/reject`, json({ comment })),

  searchKnowledge: (q: string, kind: string | null, limit = 20) => {
    const params = new URLSearchParams()
    if (q.trim()) params.set('q', q.trim())
    if (kind) params.set('kind', kind)
    params.set('limit', String(limit))
    return request<KnowledgeEntry[]>(`/knowledge/search?${params.toString()}`)
  },

  listRuntimes: () => request<RuntimeProfile[]>('/runtimes'),
  listModels: () => request<ModelProfile[]>('/models'),
  getRuntimeSettings: () => request<RuntimeSettings>('/settings/runtime-model'),
  updateRuntimeSettings: (payload: RuntimeModelRequest) =>
    request<{ runtime_key: string; model_key: string | null }>('/settings/runtime-model', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  getProductTree: (regionId: number) => request<ProductTree>(`/regions/${regionId}/product-tree`),

  createApplication: (payload: ApplicationPayload) =>
    request<ProductTree>('/product-tree/applications', json(payload)),
  updateApplication: (applicationId: number, payload: ApplicationPayload) =>
    request<ProductTree>(`/product-tree/applications/${applicationId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteApplication: (applicationId: number) =>
    request<ProductTree>(`/product-tree/applications/${applicationId}`, {
      method: 'DELETE',
    }),
  createProject: (payload: ProjectPayload) =>
    request<ProductTree>('/product-tree/projects', json(payload)),
  updateProject: (projectId: number, payload: ProjectPayload) =>
    request<ProductTree>(`/product-tree/projects/${projectId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteProject: (projectId: number) =>
    request<ProductTree>(`/product-tree/projects/${projectId}`, { method: 'DELETE' }),
  createExtensionPoint: (payload: ExtensionPointPayload) =>
    request<ProductTree>('/product-tree/extension-points', json(payload)),
  updateExtensionPoint: (extensionId: number, payload: ExtensionPointPayload) =>
    request<ProductTree>(`/product-tree/extension-points/${extensionId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteExtensionPoint: (extensionId: number) =>
    request<ProductTree>(`/product-tree/extension-points/${extensionId}`, {
      method: 'DELETE',
    }),
  createDependency: (payload: DependencyPayload) =>
    request<ProductTree>('/product-tree/dependencies', json(payload)),
  deleteDependency: (dependencyId: number) =>
    request<ProductTree>(`/product-tree/dependencies/${dependencyId}`, {
      method: 'DELETE',
    }),

  createKnowledgeEntry: (payload: KnowledgeEntryPayload) =>
    request<KnowledgeEntry>('/knowledge/entries', json(payload)),
  updateKnowledgeEntry: (entryId: number, payload: KnowledgeEntryPayload) =>
    request<KnowledgeEntry>(`/knowledge/entries/${entryId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteKnowledgeEntry: (entryId: number) =>
    request<{ deleted: boolean; id: number }>(`/knowledge/entries/${entryId}`, {
      method: 'DELETE',
    }),
}

export function apiErrorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return '发生未知错误'
}
