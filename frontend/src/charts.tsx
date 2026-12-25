import { Bar, BarChart, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Column, Corr } from './api'
const C = ['#4f46e5', '#0ea5e9', '#14b8a6', '#f59e0b', '#ef4444', '#8b5cf6']

export const Bars = ({ data, k = 'count' }: { data: object[]; k?: string }) => (
  <ResponsiveContainer height={220}><BarChart data={data}><XAxis dataKey="label" tick={{ fontSize: 11 }} /><YAxis tick={{ fontSize: 11 }} width={40} /><Tooltip /><Bar dataKey={k} fill="#4f46e5" radius={[3, 3, 0, 0]} /></BarChart></ResponsiveContainer>)

export const Donut = ({ data }: { data: { name: string; value: number }[] }) => (
  <ResponsiveContainer height={220}><PieChart><Pie data={data} dataKey="value" innerRadius={55} outerRadius={85} label={d => `${d.name} (${d.value})`}>{data.map((_, i) => <Cell key={i} fill={C[i % C.length]} />)}</Pie><Tooltip /></PieChart></ResponsiveContainer>)

export function Box({ c }: { c: Column }) {
  const [min, lo, q1, med, q3, hi, max] = c.box!
  const x = (v: number) => ((v - min) / (max - min || 1)) * 96 + 2
  return <svg width="100%" height="50" role="img" aria-label={`Box plot of ${c.name}`}>
    <title>{`Q1 ${q1}, median ${med}, Q3 ${q3}, whiskers ${lo} to ${hi}`}</title>
    <line x1={`${x(lo)}%`} x2={`${x(hi)}%`} y1="25" y2="25" stroke="#64748b" />
    <rect x={`${x(q1)}%`} width={`${x(q3) - x(q1)}%`} y="10" height="30" fill="#c7d2fe" stroke="#4f46e5" />
    <line x1={`${x(med)}%`} x2={`${x(med)}%`} y1="10" y2="40" stroke="#312e81" strokeWidth="3" />
    {[min, max].map((v, i) => (v < lo || v > hi) && <circle key={i} cx={`${x(v)}%`} cy="25" r="4" fill="#ef4444"><title>{v}</title></circle>)}
  </svg>
}

export const Heatmap = ({ corr }: { corr: Corr }) => corr.columns.length < 2 ? <p>Needs at least two numerical columns.</p> :
  <div className="overflow-auto"><table className="text-xs"><thead><tr><th />{corr.columns.map(c => <th key={c}>{c}</th>)}</tr></thead>
    <tbody>{corr.matrix.map((r, i) => <tr key={i}><th>{corr.columns[i]}</th>{r.map((v, j) => <td key={j} style={{ background: v == null ? '#f1f5f9' : `rgba(${v > 0 ? '79,70,229' : '239,68,68'},${Math.abs(v)})`, color: Math.abs(v ?? 0) > .55 ? 'white' : undefined }}>{v?.toFixed(2) ?? 'n/a'}</td>)}</tr>)}</tbody></table></div>
