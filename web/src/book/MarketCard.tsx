import { useState } from 'react'
import { copy, liveCopy } from '../content/book.ts'
import { isLiveResponse, isTicker, liveKeys, sameNum, type BookState, type LiveData, type LiveResponse, type MarketRead, type Und } from './model.ts'

type CellKey = keyof Pick<Und, 'name' | 'spot' | 'vol' | 'q' | 'cs'>

const CELLS: { key: CellKey; placeholder: string; aria: string }[] = [
  { key: 'name', placeholder: 'e.g. SPX', aria: 'Ticker' },
  { key: 'spot', placeholder: 'e.g. 6000', aria: 'Spot' },
  { key: 'vol', placeholder: 'e.g. 18', aria: 'Volatility' },
  { key: 'q', placeholder: '0', aria: 'Dividend yield' },
  { key: 'cs', placeholder: 'Only for convertibles', aria: 'Credit spread' },
]

// The endpoint fetches every ticker side by side, but a credit spread alone can take ~10 s
const LIVE_TIMEOUT_MS = 90_000

// GET /api/market (api/market.py) for these tickers. Throws an Error whose
// message says why, to finish "Couldn't load live data: ..."
async function fetchLive(keys: string[]): Promise<LiveResponse> {
  let res: Response
  try {
    res = await fetch(`/api/market?keys=${keys.map(encodeURIComponent).join(',')}`, { signal: AbortSignal.timeout(LIVE_TIMEOUT_MS) })
  } catch (e) {
    throw new Error(e instanceof DOMException && e.name === 'TimeoutError' ? liveCopy.slow : liveCopy.unreachable)
  }
  const body: unknown = await res.json().catch(() => null)
  if (!res.ok) {
    const why = (body as { error?: unknown } | null)?.error
    throw new Error(typeof why === 'string' && why ? why : liveCopy.status(res.status))
  }
  if (!isLiveResponse(body)) throw new Error(liveCopy.unreadable)
  return body
}

// e.g. "Dec 18, 1:43 PM", in the viewer's time zone
function fmtAsof(iso: string): string {
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
}

type Tone = '' | 'bad' | 'miss' | 'edited'

// The line under a field: its error first; then, after a load, where the
// number came from, or that it was edited, or why the row wasn't filled. Live
// notes apply only while the row still has the ticker they were loaded for.
function cellNote(u: Und, k: CellKey, err: string | undefined, ld: LiveData | undefined): [string, Tone] {
  if (err) return [err, 'bad']
  if (!ld) return ['', '']
  const ticker = u.name.trim().toUpperCase()
  if (k === 'name') {
    const missed = ld.missed[u.id]
    if (typeof missed !== 'string' || missed !== ticker) return ['', '']
    return [!missed ? liveCopy.noTicker : isTicker(missed) ? liveCopy.missed(missed) : liveCopy.notTicker, 'miss']
  }
  const lu = ld.unds[u.id]
  if (!lu || lu.ticker !== ticker) return ['', '']
  const was = lu.vals[k]
  if (was === undefined || sameNum(u[k], was)) return [lu.src[k] ?? '', '']
  return [liveCopy.edited(was), 'edited']
}

// The same for the rate, whose line has a standing hint
function rateNote(rate: string, err: string, ld: LiveData | undefined): [string, Tone] {
  if (err) return [err, 'bad']
  if (!ld) return [copy.rateHint, '']
  if (ld.rate === null) return [liveCopy.noRate, 'miss']
  return sameNum(rate, ld.rate) ? [liveCopy.rateLive(ld.rateSrc), ''] : [liveCopy.rateEdited(ld.rate), 'edited']
}

export default function MarketCard({
  st,
  mk,
  onChange,
  onAddUnd,
  onLive,
  showAllErrors = false,
}: {
  st: BookState
  mk: MarketRead
  onChange: (next: Partial<BookState>) => void
  onAddUnd: () => void
  // Fill the book from the endpoint's answer (against the book as it is by then)
  onLive: (res: LiveResponse) => void
  // Show errors on rows nobody has typed in yet too (once they block setting the book)
  showAllErrors?: boolean
}) {
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState('')
  const ld = st.liveData
  const rateBad = Boolean(mk.rateErr) && (st.rate !== '' || st.positions.length > 0)
  const usedBy = (id: string) => st.positions.filter((p) => p.und === id).length
  const [rateHint, rateTone] = rateNote(st.rate, rateBad ? mk.rateErr : '', ld)

  const load = async () => {
    setFailed('')
    const keys = liveKeys(st.unds)
    if (!keys.length) {
      setFailed(liveCopy.noKeys)
      return
    }
    setBusy(true)
    try {
      onLive(await fetchLive(keys))
    } catch (e) {
      setFailed(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card book-card" aria-labelledby="mk-title">
      <div className="card-head">
        <div className="stack gap-4">
          <h2 id="mk-title" className="book-card-title">
            {copy.marketTitle}
          </h2>
          <p className="sentence">{copy.marketNote}</p>
        </div>
        <button type="button" className="live-btn" disabled={busy} aria-busy={busy} onClick={load}>
          <span aria-hidden="true" className={`live-dot${busy ? ' busy' : ld ? ' on' : ''}`} />
          {busy ? liveCopy.loading : ld ? liveCopy.refresh : liveCopy.load}
        </button>
      </div>
      {ld && (
        <p role="status" className="live-note">
          {liveCopy.note(fmtAsof(ld.asof))}
        </p>
      )}
      {failed && (
        <p role="alert" className="live-note bad">
          {liveCopy.failed(failed)}
        </p>
      )}
      <div className="rate-row">
        <label htmlFor="bk-rate" className="field-label">
          {copy.rate}
        </label>
        <span className={`fld sm rate-fld${rateBad ? ' bad' : ''}`}>
          <input
            id="bk-rate"
            type="text"
            inputMode="decimal"
            autoComplete="off"
            value={st.rate}
            placeholder="e.g. 4"
            aria-invalid={rateBad}
            aria-describedby="bk-rate-hint"
            onChange={(e) => onChange({ rate: e.target.value })}
          />
          <span className="unit">%</span>
        </span>
        <span id="bk-rate-hint" className={`field-hint${rateTone ? ` ${rateTone}` : ''}`}>
          {rateHint}
        </span>
      </div>
      <div className="table-scroll">
        <div role="table" aria-label="Underlyings" className="und-table">
          <div role="row" className="und-row head">
            {copy.undHeads.map((h) => (
              <span key={h} role="columnheader">
                {h}
              </span>
            ))}
            <span />
          </div>
          {st.unds.map((u, i) => {
            const e = u.touched || showAllErrors ? mk.errs[u.id] ?? {} : {}
            const n = usedBy(u.id)
            const edit = (k: keyof Und, v: string) => {
              const list = st.unds.slice()
              list[i] = { ...list[i], [k]: v, touched: true }
              onChange({ unds: list })
            }
            return (
              <div key={u.id} role="row" className="und-row">
                {CELLS.map((c) => {
                  const bad = Boolean(e[c.key])
                  const [note, tone] = cellNote(u, c.key, e[c.key], ld)
                  return (
                    <span key={c.key} role="cell" className="stack gap-4">
                      <span className={`fld sm${bad ? ' bad' : ''}`}>
                        <input
                          type="text"
                          inputMode={c.key === 'name' ? 'text' : 'decimal'}
                          autoComplete="off"
                          value={u[c.key]}
                          placeholder={c.placeholder}
                          aria-label={`${c.aria}${u.name ? ` for ${u.name}` : ''}`}
                          aria-invalid={bad}
                          onChange={(ev) => edit(c.key, ev.target.value)}
                        />
                      </span>
                      <span className={`cell-note${tone ? ` ${tone}` : ''}`}>{note}</span>
                    </span>
                  )
                })}
                <button
                  type="button"
                  className="icon-btn"
                  disabled={n > 0}
                  aria-label={`Remove ${u.name || 'this underlying'}`}
                  title={n ? `Used by ${n}${n === 1 ? ' position' : ' positions'}` : ''}
                  onClick={() => onChange({ unds: st.unds.filter((x) => x.id !== u.id) })}
                >
                  {'×'}
                </button>
              </div>
            )
          })}
        </div>
      </div>
      {st.unds.length === 0 && <p className="small-note">{copy.noUnds}</p>}
      <div>
        <button type="button" className="secondary-btn md" onClick={onAddUnd}>
          {copy.addUnderlying}
        </button>
      </div>
    </section>
  )
}
