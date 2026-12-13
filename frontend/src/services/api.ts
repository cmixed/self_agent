import type {
  ApiErrorBody,
  ChatMessage,
  CategoryInfo,
  CategoryListResponse,
  CollectionGrantResult,
  CollectionItem,
  ChatResponse,
  DocumentCaps,
  DocumentInfo,
  GroupItem,
  HealthResponse,
  KnowledgeBase,
  KnowledgeBaseDetail,
  KnowledgeImportPreview,
  KnowledgeImportResult,
  MemoryImportPreview,
  MemoryImportResult,
  MemoryProfile,
  MemoryRecord,
  BackupImportPreview,
  BackupImportResult,
  PresetImportPreview,
  PresetImportResult,
  PresetInfo,
  PresetListResponse,
  ModelListResponse,
  OutputMode,
  OutputModeRequest,
  PermissionMatrix,
  ProviderInfo,
  ProviderListResponse,
  ProviderProbeResponse,
  RetrievalMode,
  SettingsResponse,
  ShareGraphData,
  ShareItem,
  SkillGenerateResponse,
  SkillImportPreview,
  SkillInfo,
  SkillListResponse,
  SkillResourceInfo,
  SkillResourceListResponse,
  TaskScope,
  TaskDepth,
  TaskDeleteResult,
  TaskDetail,
  TaskEmailResponse,
  TaskEvent,
  TaskListResponse,
  TaskState,
  TeamPendingSummary,
  TeamProposal,
  TeamProposalList,
} from '../types/api'

import { authFetch, getToken } from './auth'
import { cachedResource, invalidateResources } from './resourceCache'

const API_BASE = '/api'

/** 列表类数据的短 TTL：写操作会主动 invalidate，TTL 只兜底跨标签页等遗漏。 */
const DOCUMENTS_TTL_MS = 10_000
const CATEGORIES_TTL_MS = 30_000
const KNOWLEDGE_BASES_TTL_MS = 30_000

/** 任何会改变文档 / 类别 / 知识库的写操作完成后清空资源缓存。 */
function invalidateAfter<T>(promise: Promise<T>): Promise<T> {
  return promise.then((value) => {
    invalidateResources()
    return value
  })
}

export class ApiError extends Error {
  readonly status: number
  readonly errorType: string
  readonly taskId: string | null

  constructor(status: number, body: ApiErrorBody) {
    super(body.detail || body.error || `请求失败（HTTP ${status}）`)
    this.name = 'ApiError'
    this.status = status
    this.errorType = body.error_type ?? 'unknown'
    this.taskId = body.task_id ?? null
  }
}

async function toApiError(response: Response): Promise<ApiError> {
  let body: ApiErrorBody = { error: 'request_failed', error_type: 'unknown' }
  try {
    body = (await response.json()) as ApiErrorBody
  } catch {
    // 后端可能返回非 JSON 错误页，忽略解析失败
  }
  return new ApiError(response.status, body)
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await authFetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!response.ok) {
    throw await toApiError(response)
  }
  return (await response.json()) as T
}

/** 统一导入流程：上传文件并解析预览（不落库）。 */
async function uploadForPreview<T>(path: string, file: File): Promise<T> {
  const body = new FormData()
  body.append('file', file)
  // 不要手动设置 Content-Type：浏览器需要自己生成 multipart boundary
  const response = await authFetch(`${API_BASE}${path}`, { method: 'POST', body })
  if (!response.ok) {
    throw await toApiError(response)
  }
  return (await response.json()) as T
}

/** 统一导出流程：下载后端打包好的文件，并保留响应中的文件名。 */
async function downloadPackage(path: string): Promise<{ blob: Blob; filename: string }> {
  const response = await authFetch(`${API_BASE}${path}`)
  if (!response.ok) {
    throw await toApiError(response)
  }
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const match = /filename="?([^";]+)"?/.exec(disposition)
  return {
    blob: await response.blob(),
    filename: match?.[1] ?? 'export.bin',
  }
}

export function getHealth(): Promise<HealthResponse> {
  return request<HealthResponse>('/health')
}

// --- 应用设置（LLM Provider 切换） ---

export function getSettings(): Promise<SettingsResponse> {
  return request<SettingsResponse>('/settings')
}

/** 切换当前 LLM Provider（后端立即生效并持久化；未配置密钥时返回 409）。 */
export function updateLlmProvider(provider: string): Promise<SettingsResponse> {
  return request<SettingsResponse>('/settings/llm-provider', {
    method: 'PUT',
    body: JSON.stringify({ provider }),
  })
}

export function sendChat(messages: ChatMessage[], signal?: AbortSignal): Promise<ChatResponse> {
  return request<ChatResponse>('/chat', {
    method: 'POST',
    body: JSON.stringify({ messages }),
    signal,
  })
}

// --- 任务 ---

export function listTasks(
  limit = 20,
  status?: string,
  outputMode?: OutputMode,
): Promise<TaskListResponse> {
  const params = new URLSearchParams({ limit: String(limit) })
  if (status) params.set('status', status)
  if (outputMode) params.set('output_mode', outputMode)
  return request<TaskListResponse>(`/tasks?${params.toString()}`)
}

/** 批量删除历史任务（硬删除）：运行中的任务会被后端跳过。 */
export function deleteTasks(taskIds: string[]): Promise<TaskDeleteResult> {
  return request<TaskDeleteResult>(`/tasks/delete`, {
    method: 'POST',
    body: JSON.stringify({ task_ids: taskIds }),
  })
}

export function getTask(taskId: string): Promise<TaskDetail> {
  return request<TaskDetail>(`/tasks/${taskId}`)
}

export function getTaskState(taskId: string): Promise<TaskState> {
  return request<TaskState>(`/tasks/${taskId}/state`)
}

/** 把已完成任务的正文发送到邮箱（纯文本正文 + Markdown 附件）。 */
export function sendTaskEmail(taskId: string, to: string): Promise<TaskEmailResponse> {
  return request<TaskEmailResponse>(`/tasks/${encodeURIComponent(taskId)}/email`, {
    method: 'POST',
    body: JSON.stringify({ to }),
  })
}

/** 取消正在运行的任务（后端会中断进行中的模型调用并把运行标记为 cancelled）。 */
export function cancelTask(taskId: string): Promise<{ task_id: string; status: string }> {
  return request<{ task_id: string; status: string }>(`/tasks/${taskId}/cancel`, {
    method: 'POST',
  })
}

/**
 * 提交任务并消费 SSE 进度流。
 *
 * 用 fetch + ReadableStream 而非 EventSource：EventSource 只支持 GET，
 * 而任务需要 POST 请求体。
 */
export async function streamTask(
  query: string,
  onEvent: (event: TaskEvent) => void,
  signal?: AbortSignal,
  scope?: TaskScope | null,
  depth: TaskDepth = 'auto',
  useSkills = false,
  retrievalMode: RetrievalMode = 'all',
  outputMode: OutputModeRequest = 'auto',
  verbatimDocumentId?: string | null,
): Promise<void> {
  const hasScope =
    retrievalMode === 'selected' &&
    Boolean(scope && (scope.category_ids.length || scope.document_ids.length))
  return streamSse(
    '/tasks/stream',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      // retrieval_mode=all 时不传 scope（后端按整个知识库处理）；
      // none 表示本次完全不检索；depth=auto 由后端确定性路由决定。
      // verbatim 模式不进入 Agent 生成流程，verbatim_document_id 为空表示自动选择。
      body: JSON.stringify({
        query,
        depth,
        use_skills: useSkills,
        retrieval_mode: retrievalMode,
        output_mode: outputMode,
        ...(outputMode === 'verbatim' && verbatimDocumentId
          ? { verbatim_document_id: verbatimDocumentId }
          : {}),
        ...(hasScope ? { scope } : {}),
      }),
    },
    onEvent,
    signal,
  )
}

/** 从断点继续生成（同一任务，已完成的步骤不重跑）。 */
export async function streamResume(
  taskId: string,
  onEvent: (event: TaskEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  return streamSse(
    `/tasks/${encodeURIComponent(taskId)}/resume`,
    { method: 'POST' },
    onEvent,
    signal,
  )
}

/** 用同一任务内容重新生成（新任务 id，原任务记录保留）。 */
export async function streamRerun(
  taskId: string,
  onEvent: (event: TaskEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  return streamSse(
    `/tasks/${encodeURIComponent(taskId)}/rerun`,
    { method: 'POST' },
    onEvent,
    signal,
  )
}

/**
 * 观察一个已有任务的事件流（AGENTS.md §18/§19）。
 *
 * 任务执行与浏览器连接解耦：刷新页面后重新订阅即可从服务端事件缓冲区完整
 * 回放，再跟随实时事件；断开只会取消订阅，不会取消任务本身。
 */
export async function streamObserve(
  taskId: string,
  onEvent: (event: TaskEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  return streamSse(
    `/tasks/${encodeURIComponent(taskId)}/stream`,
    { method: 'GET' },
    onEvent,
    signal,
  )
}

/** 消费 SSE 任务流（fetch + ReadableStream：EventSource 不支持 POST）。 */
async function streamSse(
  path: string,
  init: RequestInit,
  onEvent: (event: TaskEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  // headers 可能是 HeadersInit（数组/Headers/对象），用 Headers 归一化后再覆盖
  const headers = new Headers(init.headers)
  headers.set('Accept', 'text/event-stream')
  const response = await authFetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    signal,
  })

  if (!response.ok) {
    throw await toApiError(response)
  }
  if (!response.body) {
    throw new ApiError(500, { error: 'no_stream', error_type: 'no_stream' })
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    let separator = buffer.indexOf('\n\n')
    while (separator !== -1) {
      const frame = buffer.slice(0, separator)
      buffer = buffer.slice(separator + 2)
      for (const line of frame.split('\n')) {
        if (!line.startsWith('data: ')) continue
        onEvent(JSON.parse(line.slice('data: '.length)) as TaskEvent)
      }
      separator = buffer.indexOf('\n\n')
    }
  }
}

// --- 知识库文档 ---

export function listDocuments(kbId?: string): Promise<{ documents: DocumentInfo[] }> {
  const query = kbId ? `?kb_id=${encodeURIComponent(kbId)}` : ''
  return cachedResource(
    `documents:${kbId ?? '*'}`,
    () => request<{ documents: DocumentInfo[] }>(`/documents${query}`),
    DOCUMENTS_TTL_MS,
  )
}

export function deleteDocument(documentId: string): Promise<{ status: string }> {
  return invalidateAfter(
    request<{ status: string }>(`/documents/${documentId}`, { method: 'DELETE' }),
  )
}

/** 把文档移动到另一个知识库（源库与目标库都需要编辑能力）。 */
export function moveDocument(documentId: string, kbId: string): Promise<DocumentInfo> {
  return invalidateAfter(
    request<DocumentInfo>(`/documents/${documentId}/kb`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kb_id: kbId }),
    }),
  )
}

// --- 知识库（一等公民）---

export function listKnowledgeBases(): Promise<{ items: KnowledgeBase[] }> {
  return cachedResource(
    'knowledge-bases',
    () => request<{ items: KnowledgeBase[] }>('/kb'),
    KNOWLEDGE_BASES_TTL_MS,
  )
}

export function getKnowledgeBase(kbId: string): Promise<KnowledgeBaseDetail> {
  return request<KnowledgeBaseDetail>(`/kb/${kbId}`)
}

export function createKnowledgeBase(payload: {
  name: string
  description?: string
  kind?: 'personal' | 'team'
}): Promise<KnowledgeBaseDetail> {
  return invalidateAfter(
    request<KnowledgeBaseDetail>('/kb', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  )
}

export function updateKnowledgeBase(
  kbId: string,
  payload: { name?: string; description?: string },
): Promise<KnowledgeBaseDetail> {
  return invalidateAfter(
    request<KnowledgeBaseDetail>(`/kb/${kbId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  )
}

export function deleteKnowledgeBase(
  kbId: string,
): Promise<{ kb_id: string; status: string; documents_removed: number }> {
  return invalidateAfter(
    request<{ kb_id: string; status: string; documents_removed: number }>(`/kb/${kbId}`, {
      method: 'DELETE',
    }),
  )
}

// --- 共享与审批 ---

export interface CreateSharePayload {
  subject_type: 'user' | 'group' | 'team'
  subject_id: string
  caps: DocumentCaps
  document_ids?: string[]
  reason?: string
}

export function createShare(kbId: string, payload: CreateSharePayload): Promise<ShareItem> {
  return invalidateAfter(
    request<ShareItem>(`/kb/${kbId}/shares`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  )
}

export function listShares(
  view: 'mine' | 'pending' | 'all' = 'mine',
): Promise<{ items: ShareItem[]; pending_count: number }> {
  return request<{ items: ShareItem[]; pending_count: number }>(`/shares?view=${view}`)
}

export function decideShare(shareId: string, approve: boolean, note = ''): Promise<ShareItem> {
  return invalidateAfter(
    request<ShareItem>(`/shares/${shareId}/decide`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ approve, note }),
    }),
  )
}

export function revokeShare(shareId: string): Promise<void> {
  return invalidateAfter(request<void>(`/shares/${shareId}`, { method: 'DELETE' }))
}

// --- 资料集与权限矩阵 ---

export function listCollections(): Promise<{ items: CollectionItem[] }> {
  return request<{ items: CollectionItem[] }>('/collections')
}

export function createCollection(payload: {
  name: string
  description?: string
}): Promise<CollectionItem> {
  return invalidateAfter(
    request<CollectionItem>('/collections', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  )
}

export function updateCollection(
  collectionId: string,
  payload: { name?: string; description?: string },
): Promise<CollectionItem> {
  return invalidateAfter(
    request<CollectionItem>(`/collections/${collectionId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  )
}

export function deleteCollection(collectionId: string): Promise<void> {
  return invalidateAfter(request<void>(`/collections/${collectionId}`, { method: 'DELETE' }))
}

export function addCollectionKb(collectionId: string, kbId: string): Promise<CollectionItem> {
  return invalidateAfter(
    request<CollectionItem>(`/collections/${collectionId}/kbs`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kb_id: kbId }),
    }),
  )
}

export function removeCollectionKb(collectionId: string, kbId: string): Promise<CollectionItem> {
  return invalidateAfter(
    request<CollectionItem>(`/collections/${collectionId}/kbs/${kbId}`, { method: 'DELETE' }),
  )
}

export function grantCollection(
  collectionId: string,
  payload: CreateSharePayload,
): Promise<{ items: CollectionGrantResult[] }> {
  return invalidateAfter(
    request<{ items: CollectionGrantResult[] }>(`/collections/${collectionId}/grant`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  )
}

export function getPermissionMatrix(subjectId: string): Promise<PermissionMatrix> {
  return request<PermissionMatrix>(`/access/matrix?subject_id=${encodeURIComponent(subjectId)}`)
}

export function updateShare(shareId: string, caps: DocumentCaps): Promise<ShareItem> {
  return invalidateAfter(
    request<ShareItem>(`/shares/${shareId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ caps }),
    }),
  )
}

export function getShareGraph(): Promise<ShareGraphData> {
  return request<ShareGraphData>('/kb/graph')
}

// --- 分组 ---

export function listGroups(): Promise<{ items: GroupItem[] }> {
  return request<{ items: GroupItem[] }>('/groups')
}

export function createGroup(name: string, description = ''): Promise<GroupItem> {
  return invalidateAfter(
    request<GroupItem>('/groups', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, description }),
    }),
  )
}

export function updateGroup(
  groupId: string,
  payload: { name?: string; description?: string },
): Promise<GroupItem> {
  return invalidateAfter(
    request<GroupItem>(`/groups/${groupId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  )
}

export function deleteGroup(groupId: string): Promise<void> {
  return invalidateAfter(request<void>(`/groups/${groupId}`, { method: 'DELETE' }))
}

export function addGroupMember(
  groupId: string,
  userId: string,
  role: 'manager' | 'member' = 'member',
): Promise<GroupItem> {
  return invalidateAfter(
    request<GroupItem>(`/groups/${groupId}/members`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_id: userId, role }),
    }),
  )
}

export function joinGroup(groupId: string): Promise<GroupItem> {
  return invalidateAfter(request<GroupItem>(`/groups/${groupId}/join`, { method: 'POST' }))
}

export function decideGroupMember(
  groupId: string,
  userId: string,
  approve: boolean,
): Promise<GroupItem> {
  return invalidateAfter(
    request<GroupItem>(`/groups/${groupId}/members/${userId}/decide?approve=${approve}`, {
      method: 'POST',
    }),
  )
}

export function removeGroupMember(groupId: string, userId: string): Promise<void> {
  return invalidateAfter(
    request<void>(`/groups/${groupId}/members/${userId}`, { method: 'DELETE' }),
  )
}

export function setGroupMemberRole(
  groupId: string,
  userId: string,
  role: 'manager' | 'member',
): Promise<GroupItem> {
  return invalidateAfter(
    request<GroupItem>(`/groups/${groupId}/members/${userId}?role=${role}`, {
      method: 'PATCH',
    }),
  )
}

/** 上传并索引文档（multipart：不要手动设置 Content-Type，交给浏览器带 boundary）。
 *
 * 用 XHR 而不是 fetch：只有 XHR 能拿到上传进度（大 PDF 时前端需要真实反馈）。
 */
export interface DocumentUploadOptions {
  /** 目标知识库；不传则进自己的个人知识库 */
  kbId?: string
  onProgress?: (percent: number) => void
}

export function uploadDocument(
  file: File,
  options: DocumentUploadOptions = {},
): Promise<DocumentInfo> {
  const { kbId, onProgress } = options
  return new Promise((resolve, reject) => {
    const form = new FormData()
    form.append('file', file)
    if (kbId) form.append('kb_id', kbId)
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${API_BASE}/documents/upload`)
    const token = getToken()
    if (token) {
      xhr.setRequestHeader('Authorization', `Bearer ${token}`)
    }
    if (onProgress) {
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable) {
          onProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)))
        }
      }
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          const document = JSON.parse(xhr.responseText) as DocumentInfo
          invalidateResources()
          resolve(document)
        } catch {
          reject(new ApiError(xhr.status, { error: 'invalid_response', error_type: 'unknown' }))
        }
        return
      }
      let body: ApiErrorBody = { error: 'request_failed', error_type: 'unknown' }
      try {
        body = JSON.parse(xhr.responseText) as ApiErrorBody
      } catch {
        // 后端可能返回非 JSON 错误页，忽略解析失败
      }
      reject(new ApiError(xhr.status, body))
    }
    xhr.onerror = () =>
      reject(
        new ApiError(0, {
          error: 'network_error',
          detail: '无法连接后端，请确认 FastAPI 已启动',
          error_type: 'network_error',
        }),
      )
    xhr.onabort = () =>
      reject(new ApiError(0, { error: 'aborted', detail: '上传已取消', error_type: 'aborted' }))
    xhr.send(form)
  })
}

/** 知识库文档原文件的访问地址（download=true 时为附件下载，否则内联预览）。 */
export function documentFileUrl(documentId: string, download = false): string {
  return `${API_BASE}/documents/${documentId}/content${download ? '?download=true' : ''}`
}

// --- 知识库导入 / 导出 ---

export function exportKnowledgeBase(): Promise<{ blob: Blob; filename: string }> {
  return downloadPackage('/documents/export')
}

export function previewKnowledgeImport(file: File): Promise<KnowledgeImportPreview> {
  return uploadForPreview<KnowledgeImportPreview>('/documents/import/preview', file)
}

export function confirmKnowledgeImport(token: string): Promise<KnowledgeImportResult> {
  return invalidateAfter(
    request<KnowledgeImportResult>('/documents/import', {
      method: 'POST',
      body: JSON.stringify({ token }),
    }),
  )
}

// --- 技能 ---

export function listSkills(): Promise<SkillListResponse> {
  return request<SkillListResponse>('/skills')
}

export function createSkill(payload: {
  name: string
  description: string
  content: string
  source_filename?: string | null
}): Promise<SkillInfo> {
  return request<SkillInfo>('/skills', { method: 'POST', body: JSON.stringify(payload) })
}

/** 从知识库文档生成技能草稿（不落库，审核后再调用 createSkill 保存）。 */
export function generateSkill(payload: {
  document_ids: string[]
  hint?: string
}): Promise<SkillGenerateResponse> {
  return request<SkillGenerateResponse>('/skills/generate', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function updateSkill(
  skillId: string,
  payload: Partial<{ name: string; description: string; content: string; enabled: boolean }>,
): Promise<SkillInfo> {
  return request<SkillInfo>(`/skills/${encodeURIComponent(skillId)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  })
}

export async function deleteSkill(skillId: string): Promise<void> {
  const response = await authFetch(`${API_BASE}/skills/${encodeURIComponent(skillId)}`, {
    method: 'DELETE',
  })
  if (!response.ok) {
    throw await toApiError(response)
  }
}

export function listSkillResources(skillId: string): Promise<SkillResourceListResponse> {
  return request<SkillResourceListResponse>(`/skills/${encodeURIComponent(skillId)}/resources`)
}

export function createSkillResource(
  skillId: string,
  payload: { name: string; content: string },
): Promise<SkillResourceInfo> {
  return request<SkillResourceInfo>(`/skills/${encodeURIComponent(skillId)}/resources`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function updateSkillResource(
  skillId: string,
  resourceId: string,
  payload: Partial<{ name: string; content: string }>,
): Promise<SkillResourceInfo> {
  return request<SkillResourceInfo>(
    `/skills/${encodeURIComponent(skillId)}/resources/${encodeURIComponent(resourceId)}`,
    { method: 'PUT', body: JSON.stringify(payload) },
  )
}

export async function deleteSkillResource(skillId: string, resourceId: string): Promise<void> {
  const response = await authFetch(
    `${API_BASE}/skills/${encodeURIComponent(skillId)}/resources/${encodeURIComponent(resourceId)}`,
    { method: 'DELETE' },
  )
  if (!response.ok) {
    throw await toApiError(response)
  }
}

// --- 技能包导入 / 导出（标准 SKILL.md 目录）---

/** 上传 zip 技能包并解析预览（不落盘）。 */
export async function previewSkillImport(file: File): Promise<SkillImportPreview> {
  const body = new FormData()
  body.append('file', file)
  // 注意：不要设置 Content-Type，浏览器需要自己带 multipart boundary
  const response = await authFetch(`${API_BASE}/skills/import/preview`, { method: 'POST', body })
  if (!response.ok) {
    throw await toApiError(response)
  }
  return (await response.json()) as SkillImportPreview
}

/** 确认导入（预览 token 一次性使用）。 */
export function confirmSkillImport(token: string): Promise<SkillInfo> {
  return request<SkillInfo>('/skills/import', {
    method: 'POST',
    body: JSON.stringify({ token }),
  })
}

/** 导出标准技能包（zip）。 */
export async function exportSkillPackage(skillId: string): Promise<Blob> {
  const response = await authFetch(`${API_BASE}/skills/${encodeURIComponent(skillId)}/export`)
  if (!response.ok) {
    throw await toApiError(response)
  }
  return await response.blob()
}

/** 导出全部技能（zip 集合：每项为标准 SKILL.md 目录）。 */
export function exportSkillsCollection(): Promise<{ blob: Blob; filename: string }> {
  return downloadPackage('/skills/export')
}

// --- 预设任务 ---

export function listPresets(outputMode?: OutputMode): Promise<PresetListResponse> {
  const query = outputMode ? `?output_mode=${outputMode}` : ''
  return request<PresetListResponse>(`/presets${query}`)
}

export function createPreset(payload: {
  title: string
  description: string
  query: string
  output_mode?: OutputMode
  scope?: TaskScope | null
  auto_run?: boolean
}): Promise<PresetInfo> {
  return request<PresetInfo>('/presets', { method: 'POST', body: JSON.stringify(payload) })
}

export function reorderPresets(
  presetIds: string[],
  outputMode: OutputMode = 'generate',
): Promise<PresetListResponse> {
  return request<PresetListResponse>('/presets/order', {
    method: 'PUT',
    body: JSON.stringify({ preset_ids: presetIds, output_mode: outputMode }),
  })
}

export function updatePreset(
  presetId: string,
  payload: Partial<{
    title: string
    description: string
    query: string
    output_mode: OutputMode
    scope: TaskScope | null
    auto_run: boolean
  }>,
): Promise<PresetInfo> {
  return request<PresetInfo>(`/presets/${encodeURIComponent(presetId)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  })
}

export async function deletePreset(presetId: string): Promise<void> {
  const response = await authFetch(`${API_BASE}/presets/${encodeURIComponent(presetId)}`, {
    method: 'DELETE',
  })
  if (!response.ok) {
    throw await toApiError(response)
  }
}

// --- 预设导入 / 导出 ---

export function exportPresets(): Promise<{ blob: Blob; filename: string }> {
  return downloadPackage('/presets/export')
}

export function previewPresetImport(file: File): Promise<PresetImportPreview> {
  return uploadForPreview<PresetImportPreview>('/presets/import/preview', file)
}

export function confirmPresetImport(token: string): Promise<PresetImportResult> {
  return request<PresetImportResult>('/presets/import', {
    method: 'POST',
    body: JSON.stringify({ token }),
  })
}

// --- 模型服务（自定义 Provider）---

export function listProviders(): Promise<ProviderListResponse> {
  return request<ProviderListResponse>('/providers')
}

export function createProvider(payload: {
  /** 留空则由后端默认使用模型名 */
  label?: string
  base_url: string
  model: string
  api_key?: string
  api_key_env?: string
  requires_api_key: boolean
  is_local: boolean
  timeout_seconds?: number
  max_retries?: number
  flavor?: string
  disable_thinking?: boolean
}): Promise<ProviderInfo> {
  return request<ProviderInfo>('/providers', { method: 'POST', body: JSON.stringify(payload) })
}

export function updateProvider(
  providerId: string,
  payload: Partial<{
    label: string
    base_url: string
    model: string
    api_key: string
    api_key_env: string
    requires_api_key: boolean
    is_local: boolean
    timeout_seconds: number
    max_retries: number
    flavor: string
    disable_thinking: boolean
  }>,
): Promise<ProviderInfo> {
  return request<ProviderInfo>(`/providers/${encodeURIComponent(providerId)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  })
}

export async function deleteProvider(providerId: string): Promise<void> {
  const response = await authFetch(`${API_BASE}/providers/${encodeURIComponent(providerId)}`, {
    method: 'DELETE',
  })
  if (!response.ok) {
    throw await toApiError(response)
  }
}

/** 发现端点可用模型（后端代理，避免跨域）。 */
export function discoverModels(baseUrl: string, providerId?: string): Promise<ModelListResponse> {
  const params = new URLSearchParams({ base_url: baseUrl })
  if (providerId) params.set('provider_id', providerId)
  return request<ModelListResponse>(`/providers/models?${params.toString()}`)
}

/** 测试连接（真实发一条极小请求）。 */
export function testProvider(payload: {
  base_url: string
  model: string
  provider_id?: string
  api_key?: string
  requires_api_key: boolean
  is_local: boolean
  timeout_seconds?: number
}): Promise<ProviderProbeResponse> {
  return request<ProviderProbeResponse>('/providers/test', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

// --- 知识库类别（多标签组织）---

export function listCategories(): Promise<CategoryListResponse> {
  return cachedResource(
    'categories',
    () => request<CategoryListResponse>('/categories'),
    CATEGORIES_TTL_MS,
  )
}

export function createCategory(payload: {
  name: string
  description?: string
}): Promise<CategoryInfo> {
  return invalidateAfter(
    request<CategoryInfo>('/categories', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  )
}

export function updateCategory(
  categoryId: string,
  payload: { name?: string; description?: string },
): Promise<CategoryInfo> {
  return invalidateAfter(
    request<CategoryInfo>(`/categories/${encodeURIComponent(categoryId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  )
}

export async function deleteCategory(categoryId: string): Promise<void> {
  const response = await authFetch(`${API_BASE}/categories/${encodeURIComponent(categoryId)}`, {
    method: 'DELETE',
  })
  if (!response.ok) {
    throw await toApiError(response)
  }
  invalidateResources()
}

/** 整组替换某文档的类别。 */
export function setDocumentCategories(
  documentId: string,
  categoryIds: string[],
): Promise<{ document_id: string; category_ids: string[] }> {
  return invalidateAfter(
    request<{ document_id: string; category_ids: string[] }>(
      `/documents/${encodeURIComponent(documentId)}/categories`,
      { method: 'PUT', body: JSON.stringify({ category_ids: categoryIds }) },
    ),
  )
}

// --- 长期记忆 ---

export function getMemory(): Promise<MemoryProfile> {
  return request<MemoryProfile>('/memory')
}

export function setPreference(key: string, value: string): Promise<MemoryProfile> {
  return request<MemoryProfile>(`/memory/preferences/${encodeURIComponent(key)}`, {
    method: 'PUT',
    body: JSON.stringify({ value }),
  })
}

export function deletePreference(key: string): Promise<MemoryProfile> {
  return request<MemoryProfile>(`/memory/preferences/${encodeURIComponent(key)}`, {
    method: 'DELETE',
  })
}

export function addMemory(kind: string, content: string): Promise<MemoryRecord> {
  return request<MemoryRecord>('/memory/memories', {
    method: 'POST',
    body: JSON.stringify({ kind, content }),
  })
}

export async function deleteMemory(memoryId: number): Promise<void> {
  const response = await authFetch(`${API_BASE}/memory/memories/${memoryId}`, { method: 'DELETE' })
  if (!response.ok) {
    throw await toApiError(response)
  }
}

// --- 长期记忆导入 / 导出 ---

export function exportMemory(): Promise<{ blob: Blob; filename: string }> {
  return downloadPackage('/memory/export')
}

export function previewMemoryImport(file: File): Promise<MemoryImportPreview> {
  return uploadForPreview<MemoryImportPreview>('/memory/import/preview', file)
}

export function confirmMemoryImport(token: string): Promise<MemoryImportResult> {
  return request<MemoryImportResult>('/memory/import', {
    method: 'POST',
    body: JSON.stringify({ token }),
  })
}

// --- 系统级一键备份 / 恢复 ---

export function exportBackup(): Promise<{ blob: Blob; filename: string }> {
  return downloadPackage('/backup/export')
}

export function previewBackupImport(file: File): Promise<BackupImportPreview> {
  return uploadForPreview<BackupImportPreview>('/backup/import/preview', file)
}

export function confirmBackupImport(token: string): Promise<BackupImportResult> {
  return invalidateAfter(
    request<BackupImportResult>('/backup/import', {
      method: 'POST',
      body: JSON.stringify({ token }),
    }),
  )
}

// --- 团队操作提案：AI 出方案 → 人工审批 → 执行 ---

/**
 * 生成方案：**不执行**任何操作，只回一份待审批的计划。
 * 与 confirm 分成两个调用，是为了让「人必须先看一眼」成为协议层面的约束。
 */
export function planTeamOps(instruction: string, dryRun = false): Promise<TeamProposal> {
  return request<TeamProposal>('/team/assistant/plan', {
    method: 'POST',
    body: JSON.stringify({ instruction, dry_run: dryRun }),
  })
}

export function confirmTeamProposal(
  proposalId: string,
  approvedOpIds: string[] | null,
  note = '',
): Promise<TeamProposal> {
  return invalidateAfter(
    request<TeamProposal>(`/team/assistant/proposals/${proposalId}/confirm`, {
      method: 'POST',
      body: JSON.stringify({ approved_op_ids: approvedOpIds, note }),
    }),
  )
}

export function rejectTeamProposal(proposalId: string, note = ''): Promise<TeamProposal> {
  return request<TeamProposal>(`/team/assistant/proposals/${proposalId}/reject`, {
    method: 'POST',
    body: JSON.stringify({ note }),
  })
}

export function listTeamProposals(limit = 20): Promise<TeamProposalList> {
  return request<TeamProposalList>(`/team/assistant/proposals?limit=${limit}`)
}

/** 团队待办汇总：侧栏徽标用，不依赖团队页是否已打开。 */
export function getTeamPendingSummary(): Promise<TeamPendingSummary> {
  return request<TeamPendingSummary>('/team/pending-summary')
}
