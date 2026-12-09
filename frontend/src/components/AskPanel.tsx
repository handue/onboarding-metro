import { useId, useRef, useEffect, useState } from 'react'
import { useAskStore } from '../store/askStore'
import { useMapStore } from '../store/mapStore'
import { originalHref } from '../lib/docLinks'
import { OWNER_LABEL } from '../lib/owners'
import TrainBuddy from './TrainBuddy'

export default function AskPanel({ onClose }: { onClose: () => void }) {
  const id = useId()
  const messages = useAskStore((s) => s.messages)
  const pending = useAskStore((s) => s.pending)
  const ask = useAskStore((s) => s.ask)
  const mapData = useMapStore((s) => s.mapData)
  const role = useMapStore((s) => s.role)
  const [text, setText] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)
  const logRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    inputRef.current?.focus()
  }, [])

  useEffect(() => {
    const el = logRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [messages, pending])

  const stations = mapData?.stations ?? []

  const distinctDocs = new Set(stations.flatMap((s) => s.sources.map((src) => src.doc)))
  const n = distinctDocs.size
  const subtitle =
    n > 0
      ? `Answers only from your ${n} guides · IBM Granite`
      : 'Answers only from your guides · IBM Granite'

  const suggestions = [...stations]
    .filter((s) => role === 'All' || s.roles.includes(role) || s.roles.includes('All'))
    .sort((a, b) => a.day - b.day)
    .slice(0, 3)
    .map((s) => `What do I need for "${s.name}"?`)

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!text.trim()) return
    void ask(text)
    setText('')
  }

  function handleChip(q: string) {
    void ask(q)
  }

  const introRow = (
    <div className="ask-row" key="intro">
      <TrainBuddy size={28} />
      <div className="ask-msg ask-bot">
        <p>
          Hi! Ask me anything about your onboarding. I answer only from your company's guides and
          show where each answer comes from.
        </p>
      </div>
    </div>
  )

  function handleKeyDown(e: React.KeyboardEvent<HTMLElement>) {
    if (e.key === 'Escape') {
      e.stopPropagation()
      onClose()
    }
  }

  return (
    <section className="ask-panel" aria-label="Ask the guides" onKeyDown={handleKeyDown}>
      <header className="ask-head">
        <TrainBuddy size={44} />
        <div>
          <h2 className="ask-title">Ask the guides</h2>
          <p className="ask-sub">{subtitle}</p>
        </div>
        <button type="button" className="btn btn-secondary ask-close" onClick={onClose}>
          Close
        </button>
      </header>
      <div className="ask-log" role="log" aria-live="polite" ref={logRef}>
        {introRow}
        {messages.map((msg) => {
          if (msg.who === 'me') {
            return (
              <div className="ask-msg ask-me" key={msg.id}>
                {msg.text}
              </div>
            )
          }
          const result = msg.result
          const bodyText = !msg.text && result ? result.note : msg.text
          return (
            <div className="ask-row" key={msg.id}>
              <TrainBuddy size={28} />
              <div className="ask-msg ask-bot">
                <p>{bodyText}</p>
                {result?.sources.map((src, i) => (
                  <figure className="ask-src" key={i}>
                    <figcaption className="ask-src-head">
                      <svg className="ask-src-icon" viewBox="0 0 16 16" aria-hidden="true">
                        <path d="M4 1.5h5.5L13 5v9.5H4z M9.5 1.5V5H13" />
                      </svg>
                      <span className="ask-src-doc">{src.doc}</span>
                      <span className="ask-src-page">page {src.page}</span>
                    </figcaption>
                    <blockquote className="ask-quote">{src.quote}</blockquote>
                    <div className="ask-src-foot">
                      {src.differs ? (
                        <span className="ask-differs">Differs</span>
                      ) : (
                        src.hr_confirmed && (
                          <span className="ask-hr">
                            <svg viewBox="0 0 12 12" aria-hidden="true">
                              <path d="M2.5 6.4l2.3 2.3 4.7-5" />
                            </svg>
                            HR confirmed
                          </span>
                        )
                      )}
                      <a
                        className="ask-src-link"
                        href={originalHref(src.doc, src.page)}
                        target="_blank"
                        rel="noreferrer"
                      >
                        View original
                        <svg viewBox="0 0 12 12" aria-hidden="true">
                          <path d="M4 2.5h5.5V8 M9.3 2.7L2.5 9.5" />
                        </svg>
                      </a>
                    </div>
                  </figure>
                ))}
                {result && !result.found && result.answer && (
                  <p className="ask-owner">
                    <span className="ask-owner-chip">{OWNER_LABEL[result.owner]}</span> can help
                    {result.station ? ` with ${result.station}` : ''}.
                  </p>
                )}
                {result && result.confirm_with_hr.length > 0 && (
                  <p className="ask-confirm">
                    HR hasn't settled {result.confirm_with_hr.join(', ')} yet. Confirm with HR
                    before you act on it.
                  </p>
                )}
                {result?.found && result.sources.some((s) => s.differs)
                  ? result.confirm_with_hr.length === 0 && (
                      <p className="ask-confirm">{result.note}</p>
                    )
                  : result?.found && <p className="ask-note">{result.note}</p>}
              </div>
            </div>
          )
        })}
        {pending && (
          <div className="ask-row">
            <TrainBuddy size={28} busy />
            <div className="ask-msg ask-bot ask-wait">Reading your guides…</div>
          </div>
        )}
      </div>
      {messages.length === 0 && (
        <div className="ask-chips">
          {suggestions.map((q) => (
            <button key={q} type="button" className="ask-chip" onClick={() => handleChip(q)}>
              {q}
            </button>
          ))}
        </div>
      )}
      <form className="ask-form" onSubmit={handleSubmit}>
        <label htmlFor={id} className="sr-only">
          Your question
        </label>
        <input
          id={id}
          ref={inputRef}
          className="ask-input"
          placeholder="Ask about any step…"
          maxLength={300}
          autoComplete="off"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" className="btn ask-send" disabled={pending || !text.trim()}>
          Ask
        </button>
      </form>
    </section>
  )
}
