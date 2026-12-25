import { useState } from 'react'
import { Activity, BarChart3, Download, LayoutDashboard, ShieldAlert, Sparkles, Table, Upload, Columns3 } from 'lucide-react'
import { api, Data, errorText, fileUrl, Info } from './api'
import { Bars, Box, Donut, Heatmap } from './charts'
import { Cleaner, Explorer } from './Tools'

const TABS = [['Dashboard', LayoutDashboard], ['Profile', Columns3], ['Quality', ShieldAlert], ['Charts', BarChart3], ['Explorer', Table], ['Cleaning', Sparkles]] as const
const SAMPLE = 'age,income,city,country\n34,52000,Addis Ababa,ET\n29,48000,addis ababa,ET\n41,,Adama,ET\n41,,Adama,ET\n38,61000,Hawassa,ET\n,55000,Adama ,ET\n36,400000,Hawassa,ET\n31,50000,,ET\n'
const tone = { high: 'bg-red-100 text-red-700', medium: 'bg-amber-100 text-amber-800', low: 'bg-sky-100 text-sky-700' }

export default function App() {
  const [tab, setTab] = useState('Dashboard'), [info, setInfo] = useState<Info>(), [data, setData] = useState<Data>()
  const [progress, setProgress] = useState<number>(), [err, setErr] = useState('')
  async function upload(f?: File) {
    if (!f || progress !== undefined) return
    if (!/\.(csv|xlsx)$/i.test(f.name)) return setErr('Upload a .csv or .xlsx file.')
    if (f.size > 20 * 1024 * 1024) return setErr('File is larger than 20 MB.')
    setErr(''); setProgress(0)
    try {
      const body = new FormData(); body.append('file', f)
      const i: Info = (await api.post('/upload', body, { onUploadProgress: e => setProgress(Math.round(100 * e.loaded / (e.total || 1))) })).data
      const [o, p, q, c] = await Promise.all(['overview', 'profile', 'quality', 'correlations'].map(x => api.get(`/dataset/${i.id}/${x}`)))
      setInfo(i); setData({ overview: o.data, profile: p.data, findings: q.data.findings, corr: c.data }); setTab('Dashboard')
    } catch (e) { setErr(errorText(e)) }
    setProgress(undefined)
  }
  const o = data?.overview
  const drop = <label onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); upload(e.dataTransfer.files[0]) }} className="panel flex cursor-pointer flex-col items-center gap-2 border-2 border-dashed text-center transition hover:border-indigo-500 focus-within:ring-2">
    <Upload className="text-indigo-600" />{progress !== undefined ? (progress < 100 ? `Uploading ${progress}%` : 'Checking your data…') : 'Drop a CSV or Excel file here, or click to choose (max 20 MB)'}
    <input type="file" accept=".csv,.xlsx" className="sr-only" onChange={e => { upload(e.target.files?.[0]); e.target.value = '' }} /></label>

  return <div className="min-h-screen md:flex">
    <aside className="bg-navy text-slate-300 p-4 md:w-56 md:shrink-0"><h1 className="mb-6 flex gap-2 text-lg font-semibold text-white"><Activity />DataDoctor</h1>
      <nav className="flex gap-1 overflow-auto md:flex-col">{TABS.map(([name, Icon]) => <button key={name} disabled={!data} onClick={() => setTab(name)} className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition disabled:opacity-40 ${tab === name ? 'bg-indigo-600 text-white' : 'hover:bg-white/10'}`}><Icon size={16} />{name}</button>)}</nav></aside>
    <main className="min-w-0 flex-1 space-y-5 p-5 lg:p-8">
      <header className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="text-2xl font-semibold">{data ? tab : 'Check your dataset’s health'}</h2>{info && <p className="text-sm text-slate-500">{info.name}, {(info.size / 1024).toFixed(1)} KB</p>}</div>
        {info && <a className="btn" href={fileUrl(info.id, 'report')}><Download size={16} />Download report</a>}</header>
      {err && <p role="alert" className="rounded-lg bg-red-50 p-3 text-red-700">{err}</p>}
      {(!data || tab === 'Dashboard') && drop}
      {!data && <button className="text-sm text-indigo-700 underline" onClick={() => upload(new File([SAMPLE], 'SAMPLE-data.csv'))}>Try it with illustrative sample data</button>}

      {data && o && info && <div key={info.id} className="space-y-5">
        {tab === 'Dashboard' && <>
          <section className="panel grid gap-6 md:grid-cols-[180px_1fr]">
            <div className="grid h-44 w-44 place-items-center rounded-full" style={{ background: `conic-gradient(${o.score >= 80 ? '#10b981' : o.score >= 60 ? '#f59e0b' : '#ef4444'} ${o.score}%, #e2e8f0 0)` }}><div className="grid h-36 w-36 place-content-center rounded-full bg-white text-center"><b className="text-5xl">{o.score}</b><span className="text-sm text-slate-500">health score</span></div></div>
            <div className="space-y-2 text-sm">{o.parts.map(p => <div key={p.name}><div className="flex justify-between"><span>{p.name} ({(p.ratio * 100).toFixed(1)}%)</span><span>{(p.max - p.lost).toFixed(1)} / {p.max}</span></div><div className="h-1.5 rounded bg-slate-100"><div className="h-full rounded bg-indigo-600" style={{ width: `${100 * (1 - p.lost / p.max)}%` }} /></div></div>)}</div>
          </section>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">{[['Rows', o.rows], ['Columns', o.columns], ['Missing values', o.missing], ['Duplicate rows', o.duplicates], ['Outliers', o.outliers], ['Constant columns', o.constant], ['Memory', `${(o.memory / 1024).toFixed(1)} KB`]].map(([a, b]) => <div key={a} className="panel transition hover:border-indigo-300"><p className="text-sm text-slate-500">{a}</p><p className="text-2xl font-semibold">{b}</p></div>)}</div>
        </>}
        {tab === 'Profile' && <div className="panel overflow-auto"><table className="w-full text-sm"><thead><tr>{['Column', 'Type', 'Missing', 'Missing %', 'Unique', 'Mean', 'Median', 'Std', 'Min', 'Max', 'Most frequent'].map(h => <th key={h}>{h}</th>)}</tr></thead><tbody>{data.profile.map(c => <tr key={c.name}>{[c.name, c.dtype, c.missing, c.missing_pct, c.unique, c.mean, c.median, c.std, c.min, c.max, c.top].map((v, i) => <td key={i}>{v ?? '–'}</td>)}</tr>)}</tbody></table></div>}
        {tab === 'Quality' && (data.findings.length ? data.findings.map((f, i) => <div key={i} className="panel"><span className={`mr-2 rounded px-2 py-0.5 text-xs font-medium ${tone[f.severity]}`}>{f.severity}</span><b>{f.column ? `${f.column}: ` : ''}{f.title}</b><p className="mt-1 text-sm text-slate-600">{f.explanation}</p></div>) : <p className="panel">No quality issues detected.</p>)}
        {tab === 'Charts' && <div className="grid gap-4 xl:grid-cols-2">
          <div className="panel"><h3>Missing values by column</h3><Bars data={data.profile.map(c => ({ label: c.name, count: c.missing }))} /></div>
          <div className="panel"><h3>Column types</h3><Donut data={Object.entries(o.types).map(([name, value]) => ({ name, value }))} /></div>
          <div className="panel xl:col-span-2"><h3>Correlation</h3><Heatmap corr={data.corr} /></div>
          {data.profile.filter(c => c.hist || c.values?.length).map(c => <div key={c.name} className="panel"><h3>{c.name}</h3><Bars data={(c.hist ?? c.values)!} />{c.box && <Box c={c} />}</div>)}
        </div>}
        {tab === 'Explorer' && <Explorer info={info} />}
        <div hidden={tab !== 'Cleaning'}><Cleaner info={info} /></div>
      </div>}
    </main></div>
}
