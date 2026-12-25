import axios from 'axios'
export const BASE = import.meta.env.VITE_API_URL ?? ''
export const api = axios.create({ baseURL: BASE + '/api' })
export const fileUrl = (id: string, path: string) => `${BASE}/api/dataset/${id}/${path}`
export const errorText = (e: any): string => typeof e?.response?.data?.detail === 'string' ? e.response.data.detail : 'Request failed. Check that the backend is running on port 8000.'
export type Info = { id: string; name: string; size: number; columns: string[] }
export type Part = { name: string; max: number; lost: number; ratio: number; cap: number }
export type Overview = { rows: number; columns: number; missing: number; duplicates: number; outliers: number; constant: number; memory: number; score: number; parts: Part[]; types: Record<string, number> }
export type Column = { name: string; dtype: string; missing: number; missing_pct: number; unique: number; mean?: number; median?: number; std?: number; min?: number; max?: number; skew?: number; top?: string; box?: number[]; hist?: { label: string; count: number }[]; values?: { label: string; count: number }[] }
export type Finding = { severity: 'high' | 'medium' | 'low'; column: string | null; title: string; explanation: string }
export type Corr = { columns: string[]; matrix: (number | null)[][] }
export type Data = { overview: Overview; profile: Column[]; findings: Finding[]; corr: Corr }
