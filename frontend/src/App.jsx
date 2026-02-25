import React, { useState, useRef } from 'react'
import ReactMarkdown from 'react-markdown'
import ChartView from './ChartView'

const API_BASE = import.meta.env.VITE_API_URL || '/api'

const FOCUS_OPTIONS = ['career', 'health', 'relationships', 'finances', 'spirituality', 'children', 'parents']

// ---------------------------------------------------------------------------
// City search using OpenStreetMap Nominatim (free, no API key)
// ---------------------------------------------------------------------------
function CitySearch({ onSelect }) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [searching, setSearching] = useState(false)
  const [selected, setSelected] = useState('')
  const debounceRef = useRef(null)

  function handleInput(e) {
    const val = e.target.value
    setQuery(val)
    setSelected('')
    clearTimeout(debounceRef.current)
    if (val.length < 2) { setResults([]); return }
    debounceRef.current = setTimeout(() => search(val), 400)
  }

  async function search(q) {
    setSearching(true)
    try {
      const url = `https://nominatim.openstreetmap.org/search?q=${encodeURIComponent(q)}&format=json&limit=6&addressdetails=1`
      const res = await fetch(url, { headers: { 'Accept-Language': 'en' } })
      const data = await res.json()
      setResults(data)
    } catch {
      setResults([])
    } finally {
      setSearching(false)
    }
  }

  function pick(item) {
    const label = item.display_name.split(',').slice(0, 3).join(', ')
    setSelected(label)
    setQuery(label)
    setResults([])
    onSelect({
      lat: parseFloat(item.lat),
      lon: parseFloat(item.lon),
      label,
    })
  }

  return (
    <div style={{ position: 'relative' }}>
      <input
        type="text"
        value={query}
        onChange={handleInput}
        placeholder="e.g. Mumbai, Delhi, London, New York…"
        style={styles.input}
        autoComplete="off"
      />
      {searching && <div style={styles.searchHint}>Searching…</div>}
      {results.length > 0 && (
        <ul style={styles.dropdown}>
          {results.map((item) => {
            const label = item.display_name.split(',').slice(0, 4).join(', ')
            return (
              <li
                key={item.place_id}
                style={styles.dropdownItem}
                onMouseDown={() => pick(item)}
              >
                {label}
              </li>
            )
          })}
        </ul>
      )}
      {selected && (
        <div style={styles.selectedCity}>
          ✓ {selected}
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Main App
// ---------------------------------------------------------------------------
export default function App() {
  const [form, setForm] = useState({
    name: '',
    birth_dt: '',
    lat: null,
    lon: null,
    timezone: 'Asia/Kolkata',
  })
  const [focus, setFocus] = useState(['career', 'health', 'relationships'])
  const [chart, setChart] = useState(null)
  const [phala, setPhala] = useState('')
  const [loading, setLoading] = useState(false)
  const [streaming, setStreaming] = useState(false)
  const [error, setError] = useState('')
  const [prediction, setPrediction] = useState('')
  const [predStreaming, setPredStreaming] = useState(false)
  const [predError, setPredError] = useState('')

  function handleCitySelect({ lat, lon }) {
    setForm(f => ({ ...f, lat, lon }))
  }

  function toggleFocus(topic) {
    setFocus(f => f.includes(topic) ? f.filter(x => x !== topic) : [...f, topic])
  }

  async function handleSubmit(e) {
    e.preventDefault()
    if (!form.lat || !form.lon) {
      setError('Please select a city from the dropdown first.')
      return
    }
    setError('')
    setChart(null)
    setPhala('')
    setPrediction('')
    setPredError('')
    setLoading(true)

    try {
      const chartRes = await fetch(`${API_BASE}/chart`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          birth_dt: form.birth_dt,
          lat: form.lat,
          lon: form.lon,
          timezone: 'Asia/Kolkata',   // backend will derive from coords in future
        }),
      })
      if (!chartRes.ok) throw new Error(await chartRes.text())
      const chartData = await chartRes.json()
      setChart(chartData)
      setLoading(false)

      setStreaming(true)
      const interpRes = await fetch(`${API_BASE}/interpret/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ chart_data: chartData, focus }),
      })
      if (!interpRes.ok) throw new Error(await interpRes.text())

      const reader = interpRes.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''
        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const raw = line.slice(6)
            if (raw === '[DONE]') break
            try { setPhala(p => p + new TextDecoder().decode(Uint8Array.from(atob(raw), c => c.charCodeAt(0)))) } catch { setPhala(p => p + raw) }
          }
        }
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
      setStreaming(false)
    }
  }

  async function fetchPrediction() {
    if (!chart || !form.lat) return
    setPrediction('')
    setPredError('')
    setPredStreaming(true)
    try {
      const res = await fetch(`${API_BASE}/predict/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          birth_dt: form.birth_dt,
          lat: form.lat,
          lon: form.lon,
          timezone: form.timezone,
          chart_data: chart,
        }),
      })
      if (!res.ok) throw new Error(await res.text())
      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''
        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const raw = line.slice(6)
            if (raw === '[DONE]') break
            try { setPrediction(p => p + new TextDecoder().decode(Uint8Array.from(atob(raw), c => c.charCodeAt(0)))) } catch { setPrediction(p => p + raw) }
          }
        }
      }
    } catch (err) {
      setPredError(err.message)
    } finally {
      setPredStreaming(false)
    }
  }

  return (
    <div style={styles.container}>
      <style>{`
        @media print {
          .no-print { display: none !important; }
          body { background: #fff !important; color: #111 !important; }
          .print-header { display: block !important; }
        }
        .print-header { display: none; }
      `}</style>

      <header style={styles.header}>
        <h1 style={styles.title}>॥ ज्योतिष ॥</h1>
        <p style={styles.subtitle}>Vedic Astrology · Parashari Tradition</p>
        <p style={styles.headerDesc}>
          Enter your birth details to generate a Jyotish birth chart — mapping the planets at the exact moment you were born.
          Get an AI-powered reading of your strengths, life themes, and time-based predictions rooted in classical Indian astrology.
        </p>
        <p style={styles.headerNote}>Planetary positions calculated using NASA JPL ephemeris data — the same precision used for space missions.</p>
      </header>

      <main style={styles.main}>
        <section style={styles.card} className="no-print">
          <h2 style={styles.cardTitle}>Birth Details</h2>
          <form onSubmit={handleSubmit} style={styles.form}>

            <div style={styles.formRow}>
              <label style={styles.label}>Your Name</label>
              <input
                type="text"
                value={form.name}
                onChange={e => setForm(f => ({ ...f, name: e.target.value }))}
                placeholder="e.g. Arjun Sharma"
                style={styles.input}
              />
            </div>

            <div style={styles.formRow}>
              <label style={styles.label}>Date & Time of Birth</label>
              <input
                type="datetime-local"
                value={form.birth_dt}
                onChange={e => setForm(f => ({ ...f, birth_dt: e.target.value }))}
                required
                style={styles.input}
              />
            </div>

            <div style={styles.formRow}>
              <label style={styles.label}>Place of Birth</label>
              <CitySearch onSelect={handleCitySelect} />
              {form.lat && (
                <div style={styles.coords}>
                  {form.lat.toFixed(4)}°, {form.lon.toFixed(4)}°
                </div>
              )}
            </div>

            <div style={styles.formRow}>
              <label style={styles.label}>Interpretation Focus</label>
              <div style={styles.chips}>
                {FOCUS_OPTIONS.map(t => (
                  <button key={t} type="button" onClick={() => toggleFocus(t)}
                    style={{ ...styles.chip, ...(focus.includes(t) ? styles.chipActive : {}) }}>
                    {t}
                  </button>
                ))}
              </div>
            </div>

            <button type="submit" disabled={loading || streaming} style={styles.submitBtn}>
              {loading ? 'Calculating chart…' : streaming ? 'Generating phala…' : 'Calculate Chart & Interpret'}
            </button>
          </form>
        </section>

        {error && <div style={styles.error} className="no-print"><strong>Error:</strong> {error}</div>}

        {chart && (
          <>
            <div style={styles.resultsHeader}>
              <div>
                {form.name && <div style={styles.resultName}>{form.name}</div>}
                <div style={styles.resultSubtitle}>
                  {chart.lagna} Lagna · {chart.nakshatra}
                </div>
              </div>
              <button
                className="no-print"
                onClick={() => window.print()}
                style={styles.pdfBtn}
              >
                Download PDF
              </button>
            </div>
            <ChartView chart={chart} />
            <YogaList yogas={chart.yogas} />
            <ShadbalTable shadbala={chart.shadbala} />
            <DashaDisplay dasha={chart.dasha} panchanga={chart.panchanga} />
          </>
        )}

        {(phala || streaming) && (
          <section style={styles.card}>
            <h2 style={styles.cardTitle}>Phala — Interpretation</h2>
            <div style={styles.phala}>
              {streaming ? (
                <pre style={styles.phalaStreaming}>{phala}<span style={styles.cursor}>▋</span></pre>
              ) : (
                <ReactMarkdown components={mdComponents}>{phala}</ReactMarkdown>
              )}
            </div>
          </section>
        )}

        {chart && !streaming && (
          <section style={styles.card}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
              <h2 style={{ ...styles.cardTitle, marginBottom: 0 }}>Predictions — Next 3 Months</h2>
              {!prediction && !predStreaming && (
                <button onClick={fetchPrediction} style={styles.predBtn}>
                  Show Predictions →
                </button>
              )}
            </div>
            {predError && <div style={styles.predError}>{predError}</div>}
            {predStreaming && (
              <pre style={styles.phalaStreaming}>
                <span style={styles.cursor}>▋</span> Calculating transits & dashas…
              </pre>
            )}
            {prediction && !predStreaming && (
              <div style={styles.phala}>
                <ReactMarkdown components={mdComponents}>{prediction}</ReactMarkdown>
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Shared markdown renderer config
// ---------------------------------------------------------------------------
const mdComponents = {
  h2:     ({children}) => <h2 style={styles.mdH2}>{children}</h2>,
  h3:     ({children}) => <h3 style={styles.mdH3}>{children}</h3>,
  p:      ({children}) => <p  style={styles.mdP}>{children}</p>,
  ul:     ({children}) => <ul style={styles.mdUl}>{children}</ul>,
  ol:     ({children}) => <ol style={styles.mdOl}>{children}</ol>,
  li:     ({children}) => <li style={styles.mdLi}>{children}</li>,
  strong: ({children}) => <strong style={styles.mdStrong}>{children}</strong>,
  em:     ({children}) => <em style={styles.mdEm}>{children}</em>,
  hr:     () => <hr style={styles.mdHr} />,
}

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

function YogaList({ yogas }) {
  if (!yogas?.length) return null
  return (
    <section style={styles.card}>
      <h2 style={styles.cardTitle}>Yogas Detected ({yogas.length})</h2>
      <ul style={styles.yogaList}>
        {yogas.map((y, i) => <li key={i} style={styles.yogaItem}>{y}</li>)}
      </ul>
    </section>
  )
}

function ShadbalTable({ shadbala }) {
  if (!shadbala || !Object.keys(shadbala).length) return null
  const sorted = Object.entries(shadbala).sort((a, b) => b[1] - a[1])
  return (
    <section style={styles.card}>
      <h2 style={styles.cardTitle}>Shadbala (Planetary Strength)</h2>
      <table style={styles.table}>
        <thead>
          <tr>
            <th style={styles.th}>Planet</th>
            <th style={styles.th}>Rupas</th>
            <th style={styles.th}>Strength</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map(([planet, val]) => (
            <tr key={planet}>
              <td style={styles.td}>{planet}</td>
              <td style={styles.td}>{val.toFixed(2)}</td>
              <td style={styles.td}>
                <span style={{ color: val >= 1.0 ? '#7bc67e' : val < 0.5 ? '#e57373' : '#ffb74d' }}>
                  {val >= 1.0 ? 'Strong' : val < 0.5 ? 'Weak' : 'Moderate'}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}

function DashaDisplay({ dasha, panchanga }) {
  return (
    <section style={styles.card}>
      <div style={{ display: 'flex', gap: 32, flexWrap: 'wrap' }}>
        {dasha?.maha_dasha && (
          <div>
            <h2 style={styles.cardTitle}>Vimshottari Dasha</h2>
            <div style={styles.dashaGrid}>
              <DashaItem label="Maha Dasha" planet={dasha.maha_dasha} end={dasha.maha_end} />
              <DashaItem label="Antar Dasha" planet={dasha.antar_dasha} end={dasha.antar_end} />
              {dasha.pratyantar_dasha && (
                <DashaItem label="Pratyantar" planet={dasha.pratyantar_dasha} end={dasha.pratyantar_end} />
              )}
            </div>
          </div>
        )}
        {panchanga?.tithi && (
          <div>
            <h2 style={styles.cardTitle}>Panchanga</h2>
            <div style={styles.panchangaGrid}>
              {Object.entries(panchanga).map(([k, v]) => v ? (
                <div key={k} style={styles.panchangaItem}>
                  <div style={styles.dashaLabel}>{k}</div>
                  <div style={styles.panchangaVal}>{v}</div>
                </div>
              ) : null)}
            </div>
          </div>
        )}
      </div>
    </section>
  )
}

function DashaItem({ label, planet, end }) {
  return (
    <div style={styles.dashaItem}>
      <div style={styles.dashaLabel}>{label}</div>
      <div style={styles.dashaPlanet}>{planet}</div>
      {end && <div style={styles.dashaEnd}>until {end}</div>}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Styles
// ---------------------------------------------------------------------------
const styles = {
  container: { maxWidth: 900, margin: '0 auto', padding: '24px 16px' },
  header: { textAlign: 'center', marginBottom: 40 },
  title: { fontSize: 42, color: '#f0c060', letterSpacing: 4, marginBottom: 8 },
  subtitle: { color: '#9e8c78', fontSize: 16 },
  headerDesc: { color: '#6a6a8a', fontSize: 14, maxWidth: 520, margin: '12px auto 0', lineHeight: 1.7 },
  headerNote: { color: '#4a5a6a', fontSize: 12, marginTop: 10, letterSpacing: 0.3 },
  main: { display: 'flex', flexDirection: 'column', gap: 24 },
  card: { background: '#1a1a2e', border: '1px solid #2d2d4a', borderRadius: 12, padding: 24 },
  cardTitle: { fontSize: 18, color: '#c9a84c', marginBottom: 16 },
  form: { display: 'flex', flexDirection: 'column', gap: 16 },
  formRow: { display: 'flex', flexDirection: 'column', gap: 6 },
  label: { fontSize: 13, color: '#9e8c78', fontWeight: 500 },
  input: {
    background: '#0d0d1a', border: '1px solid #2d2d4a', borderRadius: 8,
    color: '#e8e0d0', padding: '10px 14px', fontSize: 15, width: '100%',
  },
  dropdown: {
    position: 'absolute', top: '100%', left: 0, right: 0, zIndex: 100,
    background: '#1a1a2e', border: '1px solid #3a3a60', borderRadius: 8,
    listStyle: 'none', margin: '4px 0 0', padding: 0, maxHeight: 220, overflowY: 'auto',
  },
  dropdownItem: {
    padding: '10px 14px', cursor: 'pointer', fontSize: 13, color: '#d0c8b8',
    borderBottom: '1px solid #2d2d4a',
  },
  searchHint: { fontSize: 12, color: '#6a6a8a', marginTop: 4 },
  selectedCity: { fontSize: 12, color: '#7bc67e', marginTop: 4 },
  coords: { fontSize: 11, color: '#6a6a8a', marginTop: 2 },
  chips: { display: 'flex', flexWrap: 'wrap', gap: 8 },
  chip: {
    background: '#0d0d1a', border: '1px solid #2d2d4a', borderRadius: 20,
    color: '#9e8c78', padding: '6px 14px', cursor: 'pointer', fontSize: 13,
  },
  chipActive: { background: '#2d2230', border: '1px solid #c9a84c', color: '#f0c060' },
  submitBtn: {
    background: '#c9a84c', color: '#0d0d1a', border: 'none', borderRadius: 8,
    padding: '12px 24px', fontSize: 16, fontWeight: 700, cursor: 'pointer', marginTop: 8,
  },
  error: { background: '#2d1a1a', border: '1px solid #e57373', borderRadius: 8, padding: 16, color: '#e57373' },
  phala: { lineHeight: 1.8, color: '#d0c8b8', fontFamily: 'Georgia, serif', fontSize: 15 },
  phalaStreaming: { fontFamily: 'Georgia, serif', fontSize: 15, color: '#d0c8b8', background: 'none', border: 'none', whiteSpace: 'pre-wrap', lineHeight: 1.8, margin: 0, padding: 0 },
  cursor: { color: '#f0c060' },
  mdH2: { fontSize: 17, color: '#c9a84c', margin: '20px 0 8px', fontFamily: 'sans-serif', fontWeight: 700, borderBottom: '1px solid #2d2d4a', paddingBottom: 6 },
  mdH3: { fontSize: 15, color: '#e0c88a', margin: '14px 0 6px', fontFamily: 'sans-serif', fontWeight: 600 },
  mdP:  { margin: '0 0 10px', lineHeight: 1.75 },
  mdUl: { paddingLeft: 20, margin: '0 0 12px' },
  mdOl: { paddingLeft: 20, margin: '0 0 12px' },
  mdLi: { marginBottom: 7, lineHeight: 1.7 },
  mdStrong: { color: '#f0c060', fontWeight: 600 },
  mdEm: { color: '#a8c4e0', fontStyle: 'italic' },
  mdHr: { border: 'none', borderTop: '1px solid #2d2d4a', margin: '16px 0' },
  yogaList: { listStyle: 'none', display: 'flex', flexDirection: 'column', gap: 8 },
  yogaItem: {
    background: '#1e1e3a', border: '1px solid #3a3a60', borderRadius: 8,
    padding: '8px 14px', fontSize: 13, color: '#a8c4e0',
  },
  table: { width: '100%', borderCollapse: 'collapse' },
  th: { textAlign: 'left', padding: '8px 12px', color: '#9e8c78', fontSize: 13, borderBottom: '1px solid #2d2d4a' },
  td: { padding: '8px 12px', color: '#d0c8b8', borderBottom: '1px solid #1a1a2e' },
  dashaGrid: { display: 'flex', gap: 16, flexWrap: 'wrap' },
  dashaItem: { background: '#0d0d1a', border: '1px solid #2d2d4a', borderRadius: 10, padding: '14px 18px', minWidth: 120 },
  dashaLabel: { fontSize: 11, color: '#9e8c78', textTransform: 'uppercase', marginBottom: 4 },
  dashaPlanet: { fontSize: 20, color: '#f0c060', fontWeight: 700, marginBottom: 2 },
  dashaEnd: { fontSize: 11, color: '#6a6a8a' },
  panchangaGrid: { display: 'flex', gap: 12, flexWrap: 'wrap' },
  panchangaItem: { background: '#0d0d1a', border: '1px solid #2d2d4a', borderRadius: 8, padding: '10px 14px' },
  panchangaVal: { fontSize: 14, color: '#d0c8b8', marginTop: 2 },
  predBtn: {
    background: 'transparent', border: '1px solid #c9a84c', borderRadius: 8,
    color: '#f0c060', padding: '8px 18px', fontSize: 14, cursor: 'pointer',
  },
  predError: { color: '#e57373', fontSize: 13, marginBottom: 8 },
  resultsHeader: {
    display: 'flex', alignItems: 'center', justifyContent: 'space-between',
    padding: '12px 0 4px',
  },
  resultName: { fontSize: 22, color: '#f0c060', fontWeight: 700, letterSpacing: 1 },
  resultSubtitle: { fontSize: 13, color: '#9e8c78', marginTop: 2 },
  pdfBtn: {
    background: 'transparent', border: '1px solid #4a6a9a', borderRadius: 8,
    color: '#a8c4e0', padding: '8px 18px', fontSize: 13, cursor: 'pointer',
  },
}
