import { useEffect, useMemo, useState } from 'react'
import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { ApiError, api } from '../api/client'
import type { ColumnType, DashboardSpec, Dataset, Filters, Granularity, MeasureSpec, PublicConfig } from '../api/types'
import { Block } from '../blocks/Block'
import { useDebounced } from '../lib/useDebounced'
import { AskBox } from './AskBox'
import { ColumnReview } from './ColumnReview'
import { FilterBar } from './FilterBar'
import { Summary } from './Summary'

const FALLBACK: Record<string, string> = {
  not_configured: 'Planned by rules: no AI planner is set up on this server',
  daily_cap: "Planned by rules: the demo's daily AI limit was reached",
  visitor_cap: "Planned by rules: you've reached today's AI limit",
  timeout: "Planned by rules: the AI didn't answer in time",
  error: 'Planned by rules: the AI service returned an error',
  invalid: "Planned by rules: the AI's plan didn't fit this file",
}

interface Props {
  initial: Dataset
  config: PublicConfig | undefined
  onExpired: () => void
}

export function Workspace({ initial, config, onExpired }: Props) {
  const [ds, setDs] = useState(initial)
  const [spec, setSpec] = useState<DashboardSpec | null>(null)
  const [filters, setFilters] = useState<Filters>({ categories: {} })
  const [granularity, setGranularity] = useState<Granularity | null>(null)
  const [newIds, setNewIds] = useState<string[]>([])
  const [askMsg, setAskMsg] = useState<{ tone: 'ok' | 'info' | 'error'; text: string } | null>(null)
  const [announce, setAnnounce] = useState('')
  const typesKey = ds.columns.map((c) => `${c.name}:${c.type}`).join('|')

  const plan = useQuery({ queryKey: ['plan', ds.id, typesKey], queryFn: () => api.plan(ds.id), staleTime: Infinity, retry: false })
  useEffect(() => {
    if (plan.data) { setSpec(plan.data.spec); setNewIds([]) }
  }, [plan.data])

  const dash = useQuery({
    queryKey: ['dashboard', ds.id, spec, filters, granularity],
    queryFn: () => api.dashboard(ds.id, spec!, filters, granularity),
    enabled: !!spec, placeholderData: keepPreviousData, retry: false,
  })

  // The summary follows the filters, a moment after the last change.
  const summaryKey = useDebounced(useMemo(() => ({ spec, filters, granularity }), [spec, filters, granularity]), 900)
  const summary = useQuery({
    queryKey: ['summary', ds.id, summaryKey],
    queryFn: () => api.summary(ds.id, summaryKey.spec!, summaryKey.filters, summaryKey.granularity),
    enabled: !!summaryKey.spec, placeholderData: keepPreviousData, retry: false, staleTime: 60_000,
  })

  const retype = useMutation({
    mutationFn: (types: Record<string, ColumnType>) => api.setTypes(ds.id, types),
    onSuccess: (next) => { setDs(next); setFilters({ categories: {} }); setAnnounce('Column type changed. Re-planning the dashboard.') },
  })

  const ask = useMutation({
    mutationFn: (request: string) => api.ask(ds.id, spec!, request),
    onSuccess: (r) => {
      if (r.action === 'cannot') {
        setAskMsg({ tone: 'info', text: r.message ?? "That view can't be made from this file's columns." })
        return
      }
      setSpec(r.spec)
      setNewIds(r.new_ids)
      const q = r.spec.blocks.find((b) => b.id === r.new_ids[0])?.question
      setAskMsg({ tone: 'ok', text: `${r.action === 'replace' ? 'Replaced a view with' : 'Added'}: “${q}”. It's at the bottom of the dashboard.` })
      setAnnounce('A new view was added to the dashboard.')
      setTimeout(() => document.querySelector(`[data-block-id="${r.new_ids[0]}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 300)
    },
    onError: (e: ApiError) => setAskMsg({ tone: 'error', text: e.message }),
  })

  const expired = [plan.error, dash.error, summary.error, retype.error].some((e) => (e as ApiError | null)?.code === 'dataset_not_found')
  useEffect(() => {
    if (dash.data) setAnnounce(`Dashboard updated: ${dash.data.rows.toLocaleString('en-US')} of ${dash.data.total_rows.toLocaleString('en-US')} rows.`)
  }, [dash.data])

  const shown = dash.data?.spec ?? spec
  const setMeasure = (m: MeasureSpec) => spec && setSpec({ ...spec, measure: m })
  const removeBlock = (id: string) => {
    if (!spec) return
    setSpec({ ...spec, blocks: spec.blocks.filter((b) => b.id !== id) })
    setNewIds((ids) => ids.filter((x) => x !== id))
    setAskMsg({ tone: 'info', text: 'Removed that view.' })
  }
  const plannedBy = plan.data ? (plan.data.planned_by === 'rules' ? FALLBACK[plan.data.fallback_reason ?? ''] ?? 'Planned by rules' : `Planned by ${plan.data.planned_by}`) : null
  const noRows = dash.data && dash.data.rows === 0

  if (expired) {
    return (
      <section className="paper dash"><div className="wrap">
        <div className="notice" role="alert">
          <p><strong>This file is no longer on the server.</strong> Files are deleted an hour after your last action, so nothing is kept.</p>
          <button type="button" className="btn btn-primary btn-small" onClick={onExpired}>Upload a file again</button>
        </div>
      </div></section>
    )
  }

  return (
    <>
      <section className="dash paper" id="dashboard" aria-labelledby="h-dash">
        <div className="wrap">
          <div className="dash-head">
            <div>
              <span className="label">{ds.synthetic ? 'Dashboard · synthetic sample data' : `Dashboard · ${ds.file_type.toUpperCase()}`}</span>
              <h1 id="h-dash">{titleOf(ds, shown)}</h1>
              <p className="dash-meta mono">
                {dash.data ? `${dash.data.rows.toLocaleString('en-US')} of ${dash.data.total_rows.toLocaleString('en-US')} rows · ${dash.data.scope}` : `${ds.rows.toLocaleString('en-US')} rows`}
                {ds.sheet ? ` · sheet ${ds.sheet}` : ''}
              </p>
              {plannedBy && <p className="planner-badge"><span className="label">{plannedBy}</span></p>}
            </div>
          </div>

          {ds.notes.length > 0 && <p className="muted file-notes">{ds.notes.join(' ')}</p>}
          <ColumnReview columns={ds.columns} spec={spec} busy={retype.isPending || plan.isFetching}
            onTypes={(t) => retype.mutate(t)} onMeasure={setMeasure} />
          {retype.error && (retype.error as ApiError).code !== 'dataset_not_found' && (
            <div className="notice" data-tone="error" role="alert">{(retype.error as ApiError).message}</div>
          )}

          {shown && (
            <FilterBar filters={filters} granularity={granularity} options={dash.data?.filter_options} grain={dash.data?.granularity}
              hasDate={!!shown.date} onChange={setFilters} onGranularity={setGranularity} />
          )}

          {plan.isPending && <div className="block-state tall" role="status"><span className="label">Planning the dashboard</span></div>}
          {plan.error && (plan.error as ApiError).code !== 'dataset_not_found' && (
            <div className="notice" data-tone="error" role="alert">
              <p>The dashboard couldn't be planned: {(plan.error as ApiError).message}</p>
              <button type="button" className="btn btn-ghost btn-small" onClick={() => plan.refetch()}>Try again</button>
            </div>
          )}
          {dash.error && (dash.error as ApiError).code !== 'dataset_not_found' && (
            <div className="notice" data-tone="error" role="alert">
              <p>The dashboard couldn't be calculated: {(dash.error as ApiError).message}</p>
              <button type="button" className="btn btn-ghost btn-small" onClick={() => dash.refetch()}>Try again</button>
            </div>
          )}

          {noRows ? (
            <div className="notice empty" role="status">
              <p>No rows match these filters. Clear them to see all {dash.data!.total_rows.toLocaleString('en-US')} rows.</p>
              <button type="button" className="btn btn-primary btn-small" onClick={() => { setFilters({ categories: {} }); setGranularity(null) }}>Clear filters</button>
            </div>
          ) : (
            shown && (
              <div className="grid">
                {shown.blocks.map((b) => (
                  <Block key={b.id} block={b} data={dash.data?.blocks[b.id]} loading={dash.isFetching} isNew={newIds.includes(b.id)}
                    onRemove={b.type !== 'kpi_row' && newIds.includes(b.id) ? () => removeBlock(b.id) : undefined} />
                ))}
              </div>
            )
          )}
          {shown && !noRows && (
            <AskBox example={askExample(ds, shown)} enabled={!!config?.planner} pending={ask.isPending} message={askMsg}
              onAsk={(t) => { setAskMsg(null); ask.mutate(t) }} />
          )}
          <p className="sr-only" aria-live="polite">{announce}</p>
        </div>
      </section>

      {shown && !noRows && (
        <Summary data={summary.data} loading={summary.isFetching} stale={summary.isFetching && !!summary.data}
          error={summary.error as ApiError | null} onRetry={() => summary.refetch()} />
      )}
    </>
  )
}

/** An example request that would add something new: a category no block shows yet, or else the
 *  smallest category over time. Suggesting a view that's already on the page would do nothing. */
function askExample(ds: Dataset, spec: DashboardSpec) {
  const cats = ds.columns.filter((c) => c.type === 'category').sort((a, b) => a.distinct - b.distinct)
  const num = spec.measure.agg === 'count' ? 'rows' : (spec.measure.column ?? 'rows').replace(/_+/g, ' ')
  const shown = new Set(spec.blocks.flatMap((b) => {
    const r = b as unknown as Record<string, unknown>
    return ['category', 'series', 'split', 'rows', 'cols', 'color'].map((k) => r[k]).filter((v): v is string => typeof v === 'string')
  }))
  const word = (name: string) => name.replace(/_+/g, ' ')
  const unused = cats.find((c) => !shown.has(c.name))
  // shares of an average mean nothing, so averages get a bar, not a donut
  if (unused) return `For example: ${num} by ${word(unused.name)} as a ${spec.measure.agg === 'mean' ? 'bar chart' : 'donut'}`
  if (cats[0] && spec.date) return `For example: ${num} by ${word(cats[0].name)} over time`
  return `For example: how ${num} is spread out`
}

function titleOf(ds: Dataset, spec: DashboardSpec | null) {
  const name = spec?.title || ds.filename.replace(/\.(csv|xlsx)$/i, '').replace(/[_-]+/g, ' ')
  const nice = name.charAt(0).toUpperCase() + name.slice(1)
  return <>{nice}{spec?.date ? <em>, over time.</em> : <em>, at a glance.</em>}</>
}
