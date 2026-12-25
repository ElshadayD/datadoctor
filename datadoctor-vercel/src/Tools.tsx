import { useEffect, useState } from 'react'
import { api, errorText, form, save, Info, Overview } from './api'

export function Explorer({ info }: { info: Info }) {
  const [page, setPage] = useState(1), [search, setSearch] = useState(''), [hidden, setHidden] = useState<string[]>([])
  const [d, setD] = useState<{ columns: string[]; rows: (string | null)[][]; total: number }>(), [err, setErr] = useState('')
  useEffect(() => {
    const ctl = new AbortController()
    const t = setTimeout(() => api.post('/preview', form(info.file, { page, search }), { signal: ctl.signal })
      .then(r => { setD(r.data); setErr('') }).catch(async e => { const m = await errorText(e); if (!ctl.signal.aborted) setErr(m) }), 250)
    return () => { clearTimeout(t); ctl.abort() }
  }, [info.file, page, search])
  if (err) return <p className="text-red-600">{err}</p>
  if (!d) return <p>Loading rows…</p>
  const show = d.columns.map((c, i) => [c, i] as const).filter(([c]) => !hidden.includes(c))
  const pages = Math.max(1, Math.ceil(d.total / 15))
  return <div className="panel space-y-3">
    <input className="input w-full" placeholder="Search all columns" value={search} onChange={e => { setSearch(e.target.value); setPage(1) }} />
    <details><summary className="cursor-pointer text-sm">Choose columns</summary><div className="flex flex-wrap gap-3 pt-2 text-sm">{d.columns.map(c => <label key={c}><input type="checkbox" checked={!hidden.includes(c)} onChange={() => setHidden(h => h.includes(c) ? h.filter(x => x !== c) : [...h, c])} /> {c}</label>)}</div></details>
    <div className="overflow-auto"><table className="w-full text-sm"><thead><tr>{show.map(([c]) => <th key={c}>{c}</th>)}</tr></thead>
      <tbody>{d.rows.map((r, n) => <tr key={n} className="hover:bg-slate-50">{show.map(([c, i]) => <td key={c}>{r[i] ?? <span className="text-red-400">missing</span>}</td>)}</tr>)}</tbody></table></div>
    {!d.total && <p>No rows match. Try another search.</p>}
    <div className="flex items-center gap-3 text-sm"><button className="btn" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>Page {page} of {pages} ({d.total} rows)<button className="btn" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button></div>
  </div>
}

export function Cleaner({ info }: { info: Info }) {
  const [o, setO] = useState({ remove_duplicates: true, drop_columns: [] as string[], numeric_method: 'none', numeric_constant: 0, categorical_method: 'none', categorical_constant: 'Unknown', drop_missing_rows: false, remove_outliers: false })
  const [res, setRes] = useState<{ before: Overview; after: Overview }>(), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  const set = (p: Partial<typeof o>) => { setO({ ...o, ...p }); setRes(undefined) }
  const run = async () => { setBusy(true); setErr(''); try { setRes((await api.post('/clean', form(info.file, { options: JSON.stringify(o) }))).data) } catch (e) { setErr(await errorText(e)) } setBusy(false) }
  const check = (k: 'remove_duplicates' | 'drop_missing_rows' | 'remove_outliers', label: string) => <label className="block"><input type="checkbox" checked={o[k]} onChange={e => set({ [k]: e.target.checked })} /> {label}</label>
  return <div className="grid gap-4 lg:grid-cols-2"><div className="panel space-y-3 text-sm">
    {check('remove_duplicates', 'Remove duplicate rows')}{check('drop_missing_rows', 'Remove rows with missing values (after filling)')}{check('remove_outliers', 'Remove rows with outliers (IQR)')}
    {(['numeric', 'categorical'] as const).map(t => <div key={t} className="flex flex-wrap items-center gap-2">Fill missing {t === 'numeric' ? 'numbers' : 'categories'}
      <select className="input" value={o[`${t}_method`]} onChange={e => set({ [`${t}_method`]: e.target.value })}>{['none', ...(t === 'numeric' ? ['mean', 'median'] : ['mode']), 'constant'].map(m => <option key={m}>{m}</option>)}</select>
      {o[`${t}_method`] === 'constant' && <input className="input" aria-label="Constant value" type={t === 'numeric' ? 'number' : 'text'} value={o[`${t}_constant`]} onChange={e => set({ [`${t}_constant`]: t === 'numeric' ? Number(e.target.value) : e.target.value })} />}</div>)}
    <fieldset><legend className="font-medium">Drop columns</legend><div className="flex flex-wrap gap-3">{info.columns.map(c => <label key={c}><input type="checkbox" checked={o.drop_columns.includes(c)} onChange={e => set({ drop_columns: e.target.checked ? [...o.drop_columns, c] : o.drop_columns.filter(x => x !== c) })} /> {c}</label>)}</div></fieldset>
    <button className="btn" onClick={run} disabled={busy}>{busy ? 'Cleaning…' : 'Clean a copy'}</button>{err && <p className="text-red-600">{err}</p>}
  </div>
  <div className="panel">{!res ? <p className="text-sm text-slate-500">Choose your steps, then clean a copy. Your original stays unchanged.</p> : <>
    <table className="w-full text-sm"><thead><tr><th>Measure</th><th>Before</th><th>After</th></tr></thead><tbody>{(['score', 'rows', 'columns', 'missing', 'duplicates', 'outliers'] as const).map(k => <tr key={k}><td className="capitalize">{k}</td><td>{res.before[k]}</td><td className="font-semibold">{res.after[k]}</td></tr>)}</tbody></table>
    <div className="mt-4 flex gap-2">{['csv', 'xlsx'].map(f => <button key={f} className="btn" onClick={() => save('/download', form(info.file, { options: JSON.stringify(o), format: f }), `cleaned.${f}`).catch(async e => setErr(await errorText(e)))}>Download {f === 'csv' ? 'CSV' : 'Excel'}</button>)}</div></>}
  </div></div>
}
