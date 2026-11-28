import { Suspense, lazy, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './api/client'
import type { Dataset } from './api/types'
import { Footer } from './components/Footer'
import { FrontScreen } from './components/FrontScreen'

// The dashboard (and the chart library) loads only once a file is open.
const Workspace = lazy(() => import('./components/Workspace').then((m) => ({ default: m.Workspace })))

export default function App() {
  const [ds, setDs] = useState<Dataset | null>(null)
  const qc = useQueryClient()
  const config = useQuery({ queryKey: ['config'], queryFn: api.config, staleTime: Infinity })
  const remove = useMutation({ mutationFn: (id: string) => api.remove(id) })

  const open = (next: Dataset) => {
    setDs(next)
    requestAnimationFrame(() => document.getElementById('dashboard')?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
  }
  const leave = () => {
    setDs(null)
    qc.removeQueries({ queryKey: ['plan'] })
    qc.removeQueries({ queryKey: ['dashboard'] })
    qc.removeQueries({ queryKey: ['summary'] })
    window.scrollTo({ top: 0 })
  }

  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <header className="top ink">
        <div className="wrap top-row">
          <a className="wordmark" href="#main" aria-label="dataBot, back to top">data<span>Bot</span></a>
          <nav aria-label="Page">
            {ds ? (
              <>
                <a href="#dashboard" className="nav-link">Dashboard</a>
                <a href="#summary" className="nav-link">Summary</a>
                <button type="button" className="btn btn-ghost btn-small" onClick={leave}>New file</button>
                <button type="button" className="btn btn-ghost btn-small" disabled={remove.isPending}
                  onClick={() => remove.mutate(ds.id, { onSettled: leave })}>
                  Remove my file
                </button>
              </>
            ) : (
              <span className="label top-note">Spreadsheet in, dashboard out</span>
            )}
          </nav>
        </div>
      </header>
      <main id="main" tabIndex={-1}>
        {ds ? (
          <Suspense fallback={<div className="wrap"><div className="block-state tall" role="status"><span className="label">Loading the dashboard</span></div></div>}>
            <Workspace key={ds.id} initial={ds} config={config.data} onExpired={leave} />
          </Suspense>
        ) : <FrontScreen config={config.data} onDataset={open} />}
      </main>
      <Footer />
    </>
  )
}
