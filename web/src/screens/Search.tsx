import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type { Suggestion } from '../api/railfix'
import NetworkMap from '../components/NetworkMap'
import StationInput from '../components/StationInput'

const DEFAULT_DATE = '2027-01-15'

export default function Search() {
  const [from, setFrom] = useState<Suggestion | null>(null)
  const [to, setTo] = useState<Suggestion | null>(null)
  const [date, setDate] = useState(DEFAULT_DATE)
  const navigate = useNavigate()
  const ready = from && to && from.code !== to.code && date

  return (
    <div className="screen">
      <h1>Search trains</h1>
      <form
        className="search-form"
        onSubmit={(e) => {
          e.preventDefault()
          if (ready) navigate(`/results?from=${from.code}&to=${to.code}&date=${date}`)
        }}
      >
        <StationInput label="From" value={from} onChange={setFrom} />
        <button
          type="button"
          className="swap"
          aria-label="Swap stations"
          onClick={() => {
            setFrom(to)
            setTo(from)
          }}
        >
          ⇄
        </button>
        <StationInput label="To" value={to} onChange={setTo} />
        <label className="field">
          <span>Date</span>
          <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <button type="submit" className="primary" disabled={!ready}>
          Search
        </button>
      </form>
      {from && to && from.code === to.code && <p className="error">From and To must be different stations.</p>}
      <NetworkMap endpoints={[from?.code, to?.code].filter(Boolean) as string[]} />
    </div>
  )
}
