// Shapes returned by the FastAPI back end (backend/app/api.py).

export type ColumnType = 'date' | 'number' | 'category' | 'text'
export type Agg = 'sum' | 'mean' | 'count'
export type Size = 'full' | 'two-thirds' | 'half' | 'third'
export type Granularity = 'day' | 'week' | 'month' | 'quarter' | 'year'

export interface Column {
  name: string
  type: ColumnType
  detected_type: ColumnType
  confidence: number
  examples: string[]
  reason: string
  notes: string[]
  missing: number
  distinct: number
  unit: string | null
}

export interface Dataset {
  id: string
  filename: string
  file_type: 'csv' | 'xlsx'
  sheet: string | null
  rows: number
  columns: Column[]
  notes: string[]
  sample: string | null
  synthetic: boolean
  expires_in_minutes: number
}

export interface SampleInfo {
  key: string
  title: string
  description: string
  file_type: string
  synthetic: boolean
}

export interface MeasureSpec { column: string | null; agg: Agg }

export interface BlockSpec {
  type: 'kpi_row' | 'trend' | 'bar' | 'stacked' | 'histogram' | 'donut' | 'heatmap' | 'scatter' | 'performers' | 'table'
  id: string
  size: Size
  question: string
  measure: MeasureSpec | null
  [key: string]: unknown
}

export interface DashboardSpec {
  title: string
  measure: MeasureSpec
  date: string | null
  filters: string[]
  blocks: BlockSpec[]
  planner: 'ai' | 'rules'
  notes: string[]
}

export interface PlanResponse {
  spec: DashboardSpec
  planned_by: string
  fallback_reason: string | null
}

export interface Filters {
  date_from?: string | null
  date_to?: string | null
  categories: Record<string, string[]>
}

export interface MeasureInfo { column: string | null; agg: Agg; name: string; describe: string; unit: string | null; better: 'up' | 'down' }

export interface Kpi {
  kind: string
  label: string
  value: number | null
  unit: string | null
  display: string
  note: string | null
  formula: string
  partial: boolean
  change?: { abs: number | null; pct: number | null; direction: 'up' | 'down' | 'flat' | null; reason: string | null }
}

// Block payloads are typed loosely here and narrowed in each block component.
export type BlockData = Record<string, any> & { measure: MeasureInfo; row_count: number; empty?: boolean }

export interface DashboardResponse {
  spec: DashboardSpec
  blocks: Record<string, BlockData>
  rows: number
  total_rows: number
  scope: string
  filter_options: { categories: Record<string, string[]>; date_min?: string | null; date_max?: string | null }
  granularity: { chosen: Granularity; options: Granularity[] } | null
}

export interface AskResponse {
  action: 'add' | 'replace' | 'cannot'
  spec: DashboardSpec
  message: string | null
  new_ids: string[]
  planned_by: string
  fallback_reason: string | null
}

export interface Fact { id: string; label: string; value: number; unit: string | null; display: string; formula: string; kind: string; names: string[] }

export interface SummaryResponse {
  bullets: { text: string; spans: { start: number; end: number; fact_id: string }[]; fact_ids: string[]; source: 'ai' | 'template' }[]
  written_by: string
  fallback_reason: string | null
  stats: Record<string, number>
  facts: Fact[]
  scope: string
}

export interface RetailPreview {
  points: { label: string; short: string; value: number }[]
  kpis: Record<string, { label: string; display: string }>
  top_region: string
}

export interface PublicConfig {
  planner: string | null
  summarizer: string | null
  max_upload_mb: number
  max_rows: number
  ttl_minutes: number
}
