import axios from 'axios'
export const api = axios.create({ baseURL: '/api' })
export function form(file: File, fields: Record<string, string | number> = {}) {
  const f = new FormData(); f.append('file', file)
  Object.entries(fields).forEach(([k, v]) => f.append(k, String(v)))
  return f
}
export async function save(path: string, body: FormData, name: string) {
  const r = await api.post(path, body, { responseType: 'blob' })
  const a = document.createElement('a'); a.href = URL.createObjectURL(r.data); a.download = name; a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
export async function errorText(e: any): Promise<string> {
  let d = e?.response?.data
  if (d instanceof Blob) try { d = JSON.parse(await d.text()) } catch { d = null }
  if (e?.response?.status === 413 && !d?.detail) return 'File is too large for the server (4 MB limit).'
  return typeof d?.detail === 'string' ? d.detail : 'Request failed. Try again, or check the server logs.'
}
export type Info = { file: File; name: string; size: number; columns: string[] }
export type Part = { name: string; max: number; lost: number; ratio: number; cap: number }
export type Overview = { rows: number; columns: number; missing: number; duplicates: number; outliers: number; constant: number; memory: number; score: number; parts: Part[]; types: Record<string, number> }
export type Column = { name: string; dtype: string; missing: number; missing_pct: number; unique: number; mean?: number; median?: number; std?: number; min?: number; max?: number; skew?: number; top?: string; box?: number[]; hist?: { label: string; count: number }[]; values?: { label: string; count: number }[] }
export type Finding = { severity: 'high' | 'medium' | 'low'; column: string | null; title: string; explanation: string }
export type Corr = { columns: string[]; matrix: (number | null)[][] }
export type Data = { overview: Overview; profile: Column[]; findings: Finding[]; corr: Corr }
