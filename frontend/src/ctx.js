import { createContext, useContext } from 'react'

export const AppCtx = createContext(null)
export const useApp = () => useContext(AppCtx)

export const WEEKDAYS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']

export function weekdayOf(iso) {
  try { return WEEKDAYS[new Date(iso + 'T00:00:00').getDay()] } catch { return '' }
}
export function mdLabel(iso) {
  if (!iso) return ''
  const [, m, d] = iso.split('-')
  return `${Number(m)}月${Number(d)}日`
}
export function fmtRate(r) { return r === null || r === undefined ? '—' : Number(r).toFixed(1) + '%' }
export function fmtMinutes(n) {
  if (n === null || n === undefined) return '—'
  if (n < 60) return n + ' 分钟'
  return Math.floor(n / 60) + ' 小时 ' + (n % 60 ? (n % 60) + ' 分钟' : '').trim()
}
export const STATUS_LABEL = { planned: '待办', done: '已完成', missed: '未完成', cancelled: '已取消' }

export function errText(e) { return e?.message || String(e) }
