import { useRef, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { ApiError, api } from '../api/client'
import type { Dataset, PublicConfig } from '../api/types'
import { short } from '../lib/format'

interface Props {
  config: PublicConfig | undefined
  onDataset: (ds: Dataset) => void
}

/** The first screen's one job: get a file in. Upload, drop, or open a synthetic sample. */
export function FrontScreen({ config, onDataset }: Props) {
  const input = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  const samples = useQuery({ queryKey: ['samples'], queryFn: api.samples, staleTime: Infinity })
  const preview = useQuery({ queryKey: ['retail-preview'], queryFn: api.retailPreview, staleTime: Infinity })

  const upload = useMutation({ mutationFn: api.upload, onSuccess: onDataset })
  const sample = useMutation({ mutationFn: api.openSample, onSuccess: onDataset })
  const busy = upload.isPending || sample.isPending
  const error = (upload.error ?? sample.error) as ApiError | null

  const pick = (files: FileList | null) => {
    const f = files?.[0]
    if (!f) return
    sample.reset()
    upload.mutate(f)
  }

  const usesAI = !!(config?.planner || config?.summarizer)
  const mb = config?.max_upload_mb ?? 10
  const rows = (config?.max_rows ?? 50000).toLocaleString('en-US')

  return (
    <section
      className={`front ink${dragging ? ' is-dragging' : ''}`}
      aria-labelledby="h-front"
      onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
      onDragLeave={(e) => { if (e.currentTarget === e.target) setDragging(false) }}
      onDrop={(e) => { e.preventDefault(); setDragging(false); if (!busy) pick(e.dataTransfer.files) }}
    >
      <div className="wrap">
        <div className="front-grid">
          <div>
            <h1 id="h-front">Drop in a spreadsheet. <em>See what changed.</em></h1>
            <p className="lede">
              dataBot reads your CSV or Excel file, works out which columns are dates, numbers and categories, and builds the
              dashboard. The written summary only uses figures it calculated, and you can check every one.
            </p>
            <div className="actions">
              <button className="btn btn-primary" type="button" disabled={busy} onClick={() => input.current?.click()} aria-describedby="limits">
                {upload.isPending ? 'Reading your file' : 'Choose a CSV or Excel file'}
              </button>
              <input ref={input} type="file" accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                className="sr-only" tabIndex={-1} aria-hidden="true" onChange={(e) => { pick(e.target.files); e.target.value = '' }} />
            </div>
            <p className="fineprint" id="limits">
              CSV or .xlsx, up to {mb} MB and {rows} rows. You can also drop the file anywhere on this panel.
            </p>
            <p className="privacy">
              Your file is read in memory and deleted within {config?.ttl_minutes ?? 60} minutes of your last action. Nothing is stored.{' '}
              {usesAI
                ? 'Column names and calculated totals are sent to an AI model to plan the charts and write the summary; your rows are not.'
                : 'Nothing leaves this server.'}
            </p>
            {error && (
              <div className="notice" data-tone="error" role="alert">
                <strong>That file didn't work.</strong> {error.message}
              </div>
            )}

            <div className="samples" role="group" aria-labelledby="h-samples">
              <h2 id="h-samples" className="label">Try a sample · synthetic data</h2>
              <ul>
                {(samples.data ?? []).map((s) => (
                  <li key={s.key}>
                    <button className="sample" type="button" disabled={busy} onClick={() => { upload.reset(); sample.mutate(s.key) }}>
                      <span className="sample-title">{sample.isPending && sample.variables === s.key ? 'Opening' : s.title}</span>
                      <span className="sample-desc">{s.description}</span>
                    </button>
                  </li>
                ))}
              </ul>
              {samples.isError && <p className="muted">The samples couldn't be listed. Uploading still works.</p>}
            </div>
          </div>

          <HeroChart points={preview.data?.points} />
        </div>

        {preview.data && (
          <div className="strip" aria-label="Headline figures from the retail sample">
            <span>Retail sample</span>
            <span>Total sales <b>{preview.data.kpis.total?.display}</b></span>
            <span>{preview.data.kpis.latest?.label} <b>{preview.data.kpis.latest?.display}</b></span>
            <span>{preview.data.kpis.change?.label} <b>{preview.data.kpis.change?.display}</b></span>
            <span>Largest region <b>{preview.data.top_region}</b></span>
            <span className="strip-end">
              <button type="button" className="textlink" disabled={busy} onClick={() => { upload.reset(); sample.mutate('retail_sales') }}>
                Open the retail dashboard
              </button>
            </span>
          </div>
        )}
      </div>
    </section>
  )
}

/** A plain SVG line of the real retail sample, so the front screen doesn't need the chart library. */
function HeroChart({ points }: { points?: { label: string; short: string; value: number }[] }) {
  if (!points || points.length < 2) return <div className="hero-chart" aria-hidden="true" />
  const W = 520, H = 300, T = 18, B = 26
  const vals = points.map((p) => p.value)
  const lo = Math.min(...vals) * 0.92, hi = Math.max(...vals) * 1.04
  const x = (i: number) => 8 + (i * (W - 16)) / (points.length - 1)
  const y = (v: number) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B)
  const last = points.length - 1
  const d = points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(p.value).toFixed(1)}`).join(' ')
  return (
    <figure className="hero-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" width="100%" height="300" preserveAspectRatio="none"
        aria-label={`Monthly sales in the retail sample, ${points[0].label} to ${points[last].label}. Latest: ${points[last].label}, ${short(points[last].value)}.`}>
        {points.map((p, i) => <line key={`s${i}`} x1={x(i)} x2={x(i)} y1={y(p.value)} y2={H - B} stroke="rgba(238,237,232,0.12)" vectorEffect="non-scaling-stroke" />)}
        <path d={d} fill="none" stroke="rgba(238,237,232,0.55)" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="hero-dots" aria-hidden="true">
        {points.map((p, i) => (
          <span key={i} className={i === last ? 'dot last' : 'dot'} style={{ left: `${(x(i) / W) * 100}%`, top: `${(y(p.value) / H) * 300}px` }} />
        ))}
        {points.map((p, i) => i % 6 === 0 && (
          <span key={`t${i}`} className="hero-tick" style={{ left: `${(x(i) / W) * 100}%` }}>{p.short}</span>
        ))}
      </div>
      <figcaption className="label">Retail sample · monthly sales · highlighted: {points[last].label}</figcaption>
    </figure>
  )
}
