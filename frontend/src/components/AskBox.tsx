import { useState } from 'react'

interface Props {
  example: string
  enabled: boolean
  pending: boolean
  message: { tone: 'ok' | 'info' | 'error'; text: string } | null
  onAsk: (request: string) => void
}

/** "Ask for a different view": plain words in, a new block (or a plain reason why not) out. */
export function AskBox({ example, enabled, pending, message, onAsk }: Props) {
  const [text, setText] = useState('')
  return (
    <form className="ask" onSubmit={(e) => { e.preventDefault(); if (text.trim() && !pending) onAsk(text.trim()) }}>
      <label htmlFor="ask" className="label">Ask for a different view</label>
      <div className="ask-row">
        <input id="ask" className="control" type="text" maxLength={200} autoComplete="off" disabled={!enabled || pending}
          placeholder={example} value={text} onChange={(e) => setText(e.target.value)}
          aria-describedby="ask-status" />
        <button type="submit" className="btn btn-primary btn-small" disabled={!enabled || pending || !text.trim()}>
          {pending ? 'Planning a new view' : 'Add this view'}
        </button>
      </div>
      <p id="ask-status" className={`ask-status${message ? ` tone-${message.tone}` : ''}`} role="status">
        {!enabled
          ? 'Asking for a different view needs the AI planner, which isn’t set up on this server.'
          : message?.text ?? 'The AI picks a chart from the dashboard’s menu; the code still calculates every number.'}
      </p>
    </form>
  )
}
