import type {
  AskResponse, ColumnType, DashboardResponse, DashboardSpec, Dataset, Filters, Granularity, PlanResponse,
  PublicConfig, RetailPreview, SampleInfo, SummaryResponse,
} from './types'

/** An error the back end explained, with its stable code and a message a visitor can act on. */
export class ApiError extends Error {
  code: string
  status: number
  constructor(code: string, message: string, status: number) {
    super(message)
    this.code = code
    this.status = status
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`/api${path}`, init)
  } catch {
    throw new ApiError('offline', "The server can't be reached. Check your connection and try again.", 0)
  }
  let body: any = null
  try {
    body = await res.json()
  } catch {
    /* non-JSON error page */
  }
  if (!res.ok) {
    throw new ApiError(body?.code ?? 'server_error', body?.message ?? 'Something went wrong on our side. Try again in a moment.', res.status)
  }
  return body as T
}

const json = (method: string, data: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(data),
})

export const api = {
  config: () => call<PublicConfig>('/config'),
  samples: () => call<SampleInfo[]>('/samples'),
  retailPreview: () => call<RetailPreview>('/samples/retail_sales/preview'),
  openSample: (key: string) => call<Dataset>(`/samples/${encodeURIComponent(key)}`, { method: 'POST' }),
  upload: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return call<Dataset>('/datasets', { method: 'POST', body: form })
  },
  setTypes: (id: string, types: Record<string, ColumnType>) => call<Dataset>(`/datasets/${id}/columns`, json('PATCH', { types })),
  plan: (id: string) => call<PlanResponse>(`/datasets/${id}/plan`, { method: 'POST' }),
  ask: (id: string, spec: DashboardSpec, request: string) => call<AskResponse>(`/datasets/${id}/ask`, json('POST', { spec, request })),
  dashboard: (id: string, spec: DashboardSpec, filters: Filters, granularity: Granularity | null) =>
    call<DashboardResponse>(`/datasets/${id}/dashboard`, json('POST', { spec, filters, granularity })),
  summary: (id: string, spec: DashboardSpec, filters: Filters, granularity: Granularity | null) =>
    call<SummaryResponse>(`/datasets/${id}/summary`, json('POST', { spec, filters, granularity })),
  remove: (id: string) => call<{ deleted: boolean }>(`/datasets/${id}`, { method: 'DELETE' }),
}
