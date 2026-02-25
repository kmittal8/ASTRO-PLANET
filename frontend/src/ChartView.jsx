import React, { useEffect, useRef } from 'react'
import * as d3 from 'd3'

/**
 * ChartView — North Indian style Vedic chart (square diamond layout)
 * Houses are fixed squares; planets are placed by sign.
 */
export default function ChartView({ chart }) {
  const svgRef = useRef(null)

  useEffect(() => {
    if (!chart || !svgRef.current) return
    drawChart(svgRef.current, chart)
  }, [chart])

  return (
    <section style={styles.card}>
      <h2 style={styles.cardTitle}>Natal Chart (D1 Rasi)</h2>
      <div style={styles.chartWrap}>
        <svg ref={svgRef} width="440" height="440" />
        <PlanetTable planets={chart.planets} lagna={chart.lagna} />
      </div>
      {chart.errors?.length > 0 && (
        <div style={styles.warnings}>
          <strong>Notes:</strong> {chart.errors.join(' | ')}
        </div>
      )}
    </section>
  )
}

// ---------------------------------------------------------------------------
// D3 drawing — North Indian chart grid
// ---------------------------------------------------------------------------

/*
  North Indian layout (12 rhombus-shaped cells numbered by house):
  The chart is a 4x4 grid; certain cells are unused (corners are filled).

  Grid position map (row,col) → house number (1-based, Lagna = H1):
  (0,1)=12  (0,2)=11
  (1,0)=1   (1,1)=2   (1,2)=10  (1,3)=9   (but typically stored differently)

  Simplified square layout for clarity:
  ┌────┬────┬────┬────┐
  │ 12 │ 11 │ 10 │  9 │
  ├────┼────┼────┼────┤
  │  1 │    │    │  8 │
  ├────┼    ┼    ┼────┤
  │  2 │    │    │  7 │
  ├────┼────┼────┼────┤
  │  3 │  4 │  5 │  6 │
  └────┴────┴────┴────┘
  Center 4 cells are the inner diamond, not used for planets.
*/

const HOUSE_CELLS = [
  // [row, col, house]  — 0-indexed in a 4x4 grid
  [0, 0, 12], [0, 1, 11], [0, 2, 10], [0, 3, 9],
  [1, 0, 1],                            [1, 3, 8],
  [2, 0, 2],                            [2, 3, 7],
  [3, 0, 3],  [3, 1, 4],  [3, 2, 5],  [3, 3, 6],
]

const SIGNS = ['Aries','Taurus','Gemini','Cancer','Leo','Virgo',
               'Libra','Scorpio','Sagittarius','Capricorn','Aquarius','Pisces']

const PLANET_ABBR = {
  Sun: 'Su', Moon: 'Mo', Mars: 'Ma', Mercury: 'Me', Jupiter: 'Ju',
  Venus: 'Ve', Saturn: 'Sa', Rahu: 'Ra', Ketu: 'Ke',
  Uranus: 'Ur', Neptune: 'Ne', Pluto: 'Pl', Lagna: 'As',
}

const PLANET_COLORS = {
  Sun: '#f0c060', Moon: '#a8d8ea', Mars: '#e57373', Mercury: '#81c784',
  Jupiter: '#ffcc80', Venus: '#f48fb1', Saturn: '#b0bec5',
  Rahu: '#b39ddb', Ketu: '#ff8a65', Lagna: '#ffffff',
}

function drawChart(svgEl, chart) {
  const SIZE = 440
  const CELL = SIZE / 4
  const PADDING = 8

  const svg = d3.select(svgEl)
  svg.selectAll('*').remove()

  // Background
  svg.append('rect').attr('width', SIZE).attr('height', SIZE)
    .attr('fill', '#0d0d1a')

  // Determine lagna sign index to map signs → houses
  const lagnaSign = chart.lagna
  const lagnaSignIdx = SIGNS.indexOf(lagnaSign)

  // For each house (1-12), compute which sign it is
  function houseSign(houseNum) {
    const signIdx = (lagnaSignIdx + houseNum - 1) % 12
    return SIGNS[signIdx]
  }

  // Build map: sign → list of planet names in that sign
  const signPlanets = {}
  SIGNS.forEach(s => signPlanets[s] = [])

  Object.entries(chart.planets || {}).forEach(([planet, data]) => {
    const sign = data?.sign
    if (sign && signPlanets[sign] !== undefined) {
      signPlanets[sign].push(planet)
    }
  })
  // Add Lagna marker
  if (lagnaSign) {
    signPlanets[lagnaSign].push('Lagna')
  }

  // Draw cells
  HOUSE_CELLS.forEach(([row, col, house]) => {
    const x = col * CELL
    const y = row * CELL
    const sign = houseSign(house)
    const planets = signPlanets[sign] || []

    // Cell background
    svg.append('rect')
      .attr('x', x + 1).attr('y', y + 1)
      .attr('width', CELL - 2).attr('height', CELL - 2)
      .attr('fill', '#1a1a2e')
      .attr('stroke', '#2d2d4a')
      .attr('stroke-width', 1.5)

    // House number (top-left)
    svg.append('text')
      .attr('x', x + PADDING).attr('y', y + PADDING + 11)
      .attr('fill', '#3a3a60').attr('font-size', 11)
      .text(house)

    // Sign name (center, small)
    svg.append('text')
      .attr('x', x + CELL / 2).attr('y', y + PADDING + 24)
      .attr('fill', '#5a5a7a').attr('font-size', 9)
      .attr('text-anchor', 'middle')
      .text(sign.slice(0, 3).toUpperCase())

    // Planet abbreviations
    planets.forEach((planet, i) => {
      const abbr = PLANET_ABBR[planet] || planet.slice(0, 2)
      const color = PLANET_COLORS[planet] || '#e8e0d0'
      const py = y + 42 + i * 16
      const px = x + CELL / 2

      if (py > y + CELL - 8) return // overflow guard

      svg.append('text')
        .attr('x', px).attr('y', py)
        .attr('fill', color).attr('font-size', 13)
        .attr('font-weight', planet === 'Lagna' ? 700 : 400)
        .attr('text-anchor', 'middle')
        .text(abbr)
    })
  })

  // Center diamond — draw an X dividing the middle 2x2 into 4 triangles
  const cx = SIZE / 2
  const cy = SIZE / 2
  const half = CELL

  // Center box
  svg.append('rect')
    .attr('x', CELL).attr('y', CELL)
    .attr('width', CELL * 2).attr('height', CELL * 2)
    .attr('fill', '#111122').attr('stroke', '#2d2d4a')
    .attr('stroke-width', 1.5)

  // X lines
  const lineStyle = { stroke: '#2d2d4a', 'stroke-width': 1.5 }
  svg.append('line')
    .attr('x1', CELL).attr('y1', CELL)
    .attr('x2', CELL * 3).attr('y2', CELL * 3)
    .attr('stroke', '#2d2d4a').attr('stroke-width', 1.5)
  svg.append('line')
    .attr('x1', CELL * 3).attr('y1', CELL)
    .attr('x2', CELL).attr('y2', CELL * 3)
    .attr('stroke', '#2d2d4a').attr('stroke-width', 1.5)

  // Center label
  svg.append('text')
    .attr('x', cx).attr('y', cy - 8)
    .attr('fill', '#c9a84c').attr('font-size', 13)
    .attr('font-weight', 700).attr('text-anchor', 'middle')
    .text('D1')
  svg.append('text')
    .attr('x', cx).attr('y', cy + 10)
    .attr('fill', '#6a6a8a').attr('font-size', 10)
    .attr('text-anchor', 'middle')
    .text(lagnaSign)
}

// ---------------------------------------------------------------------------
// Planet table alongside chart
// ---------------------------------------------------------------------------

function PlanetTable({ planets, lagna }) {
  if (!planets) return null
  const entries = Object.entries(planets).filter(([k]) => k !== 'Lagna')

  return (
    <table style={styles.table}>
      <thead>
        <tr>
          <th style={styles.th}>Planet</th>
          <th style={styles.th}>Sign</th>
          <th style={styles.th}>Degree</th>
        </tr>
      </thead>
      <tbody>
        {entries.map(([planet, data]) => (
          <tr key={planet}>
            <td style={{ ...styles.td, color: PLANET_COLORS[planet] || '#e8e0d0' }}>
              {planet}
            </td>
            <td style={styles.td}>{data.sign}</td>
            <td style={styles.td}>{data.degree?.toFixed(2)}°</td>
          </tr>
        ))}
        <tr>
          <td style={{ ...styles.td, color: '#ffffff', fontWeight: 700 }}>Lagna</td>
          <td style={styles.td}>{lagna}</td>
          <td style={styles.td}>—</td>
        </tr>
      </tbody>
    </table>
  )
}

// ---------------------------------------------------------------------------
// Styles
// ---------------------------------------------------------------------------

const styles = {
  card: {
    background: '#1a1a2e', border: '1px solid #2d2d4a',
    borderRadius: 12, padding: 24,
  },
  cardTitle: { fontSize: 18, color: '#c9a84c', marginBottom: 16 },
  chartWrap: {
    display: 'flex', gap: 24, flexWrap: 'wrap', alignItems: 'flex-start',
  },
  warnings: {
    marginTop: 12, padding: '8px 12px', background: '#1e1a0e',
    borderRadius: 6, fontSize: 12, color: '#9e8c78',
  },
  table: { borderCollapse: 'collapse', fontSize: 13, minWidth: 200 },
  th: {
    textAlign: 'left', padding: '6px 12px', color: '#9e8c78',
    borderBottom: '1px solid #2d2d4a',
  },
  td: { padding: '5px 12px', color: '#d0c8b8', borderBottom: '1px solid #1a1a2e' },
}
