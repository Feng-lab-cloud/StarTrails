import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { useApp, errText } from '../ctx'

function fmtBytes(n) { return n < 1024 ? n + ' B' : (n / 1024).toFixed(1) + ' KB' }

export default function Settings() {
  const { scope, setScope, settings, reloadSettings, toast } = useApp()
  const [tz, setTz] = useState('')
  const [tc, setTc] = useState('')
  const [stats, setStats] = useState(null)
  const [sample, setSample] = useState(null)
  const [backups, setBackups] = useState([])
  const [payload, setPayload] = useState('')
  const fileRef = useRef(null)

  useEffect(() => {
    if (settings) { setTz(settings.timezone || ''); setTc(settings.test_clock || '') }
  }, [settings])

  const loadStats = useCallback(async () => {
    try {
      const [a, b, s, bl] = await Promise.all([api.stats('real'), api.stats('sample'), api.sampleStatus(), api.backupList()])
      setStats({ real: a.counts, sample: b.counts }); setSample(s); setBackups(bl.items || [])
    } catch (e) { toast(errText(e), 'err') }
  }, [toast])
  useEffect(() => { loadStats() }, [loadStats])

  const saveTimezone = async () => {
    try { await api.patchSettings({ timezone: tz }); await reloadSettings(); toast('时区已保存') }
    catch (e) { toast(errText(e), 'err') }
  }
  const toggleMotion = async () => {
    try { await api.patchSettings({ reduce_motion: !settings.reduce_motion }); await reloadSettings(); toast('偏好已保存') }
    catch (e) { toast(errText(e), 'err') }
  }
  const saveClock = async (v) => {
    try { await api.patchSettings({ test_clock: v }); await reloadSettings(); toast(v ? '测试时钟已开启' : '已恢复真实时间') }
    catch (e) { toast(errText(e), 'err') }
  }
  const loadSample = async () => {
    try { const r = await api.loadSample(); toast(`已载入虚构示例数据（新建 ${r.created ?? ''} 条）`); setScope('sample'); loadStats() }
    catch (e) { toast(errText(e), 'err') }
  }
  const clearSample = async () => {
    if (!window.confirm('清空全部「虚构示例」数据？（我的数据不受影响）')) return
    try { await api.clearSample(); toast('示例数据已清空'); setScope('real'); loadStats() }
    catch (e) { toast(errText(e), 'err') }
  }
  const makeBackup = async () => {
    try { const r = await api.backupFile(); toast(`已生成 ${r.name}（${fmtBytes(r.bytes)}）`); loadStats() }
    catch (e) { toast(errText(e), 'err') }
  }
  const onFile = (e) => {
    const f = e.target.files?.[0]; if (!f) return
    const r = new FileReader(); r.onload = () => setPayload(String(r.result || '')); r.readAsText(f, 'utf-8')
  }
  const doRestore = async () => {
    if (!payload.trim()) { toast('请先选择备份文件', 'err'); return }
    if (!window.confirm('将覆盖当前记录、示例及偏好，清除 AI 解读并取消待确认操作。连接与授权保留，文件原件需另行复制。确定恢复？')) return
    try {
      const data = JSON.parse(payload)
      const r = await api.restore(data)
      toast(`恢复成功：${r.records_after} 条记录`)
      fileRef.current.value='';setPayload('');await reloadSettings();loadStats()
    } catch (e) { toast(e instanceof SyntaxError ? '备份文件不是有效 JSON' : errText(e), 'err') }
  }
  const doReset = async (which) => {
    const label = which === 'all' ? '全部数据（含示例）' : '我的数据（不含示例）'
    if (!window.confirm(`确定清空${label}？此操作不可撤销。`)) return
    try { await api.reset(which, true); toast('已清空 ' + label); loadStats() } catch (e) { toast(errText(e), 'err') }
  }

  if (!settings) return <div className="card"><p className="muted">正在读取设置…</p></div>

  return (
    <div>
      <div className="hero">
        <div className="eyebrow">SETTINGS · 设置</div>
        <h1>设置与数据</h1>
        <p className="sub">管理本地记录、备份与迁移。云库和 AI 可分别配置。</p>
      </div>

      <div className="grid grid-2">
        <div className="card">
          <div className="card-head"><h3 className="card-title">偏好</h3><span className="chip">只存本机</span></div>
          <div className="setting-row">
            <div><b>时区</b><div className="muted small">影响「今天」与所有日期判断，默认 Asia/Shanghai</div></div>
            <div className="row"><input className="input" style={{ width: 170 }} value={tz} onChange={(e) => setTz(e.target.value)} aria-label="时区" /><button className="btn btn-sm" onClick={saveTimezone}>保存</button></div>
          </div>
          <div className="setting-row">
            <div><b>减少动效</b><div className="muted small">关闭星星闪烁和流星动画，也跟随系统的「减少动态效果」设置</div></div>
            <button type="button" className={'toggle' + (settings.reduce_motion ? ' on' : '')} onClick={toggleMotion} aria-label="减少动效开关" aria-pressed={settings.reduce_motion} />
          </div>
          <div className="setting-row">
            <div><b>测试时钟</b><div className="muted small">仅用于演示「今天」可重现。留空 = 使用真实时间</div></div>
            <div className="row">
              <input className="input" style={{ width: 220 }} value={tc} onChange={(e) => setTc(e.target.value)} placeholder="2026-09-30T09:00:00+08:00" aria-label="测试时钟" />
              <button className="btn btn-sm" onClick={() => saveClock(tc)}>保存</button>
              {settings.test_clock && <button className="btn btn-sm btn-ghost" onClick={() => { setTc(''); saveClock('') }}>清除</button>}
              <button className="btn btn-sm" onClick={() => { setTc('2026-09-30T09:00:00+08:00') }}>填入示例时刻</button>
            </div>
          </div>
          <div className="setting-row">
            <div><b>当前范围</b><div className="muted small">右上角随时切换「我的数据 / 虚构示例」</div></div>
            <span className="chip cyan">{scope === 'sample' ? '虚构示例数据' : '我的数据'}</span>
          </div>
        </div>

        <div className="card">
          <div className="card-head"><h3 className="card-title">数据概览</h3><span className="small muted">schema v{settings.schema_version}</span></div>
          {stats && (
            <div className="grid grid-3">
              <div className="stat cyan"><div className="num">{stats.real.grades + stats.real.events + stats.real.people}</div><div className="lbl">我的记录 · 成绩 {stats.real.grades} / 日程 {stats.real.events} / 联系人 {stats.real.people}</div></div>
              <div className="stat violet"><div className="num">{stats.sample.grades + stats.sample.events + stats.sample.people}</div><div className="lbl">虚构示例 · 成绩 {stats.sample.grades} / 日程 {stats.sample.events} / 联系人 {stats.sample.people}</div></div>
              <div className="stat gold"><div className="num">{sample?.count ?? 0}</div><div className="lbl">示例数据条数</div></div>
            </div>
          )}
          <div className="small muted mt12">数据目录：<code>{settings.data_dir}</code></div>
          <div className="row mt12">
            <button className="btn btn-primary btn-sm" onClick={loadSample}>载入虚构示例数据</button>
            <button className="btn btn-sm" onClick={clearSample} disabled={!sample?.count}>清空示例数据</button>
          </div>
          <p className="faint small mt8">虚构示例是 7 条成绩 + 6 项日程 + 3 位联系人（含跨月改期、缺考等演示），不含任何真实个人信息。</p>
        </div>
      </div>

      <div className="grid grid-2 mt16">
        <div className="card">
          <div className="card-head"><h3 className="card-title">备份与迁移</h3><span className="chip">JSON 快照</span></div>
          <p className="small muted">包含个人记录与私密备注，请妥善保管。快照不含文件原件、密钥、授权和 AI 解读。请另行复制数据目录中的 blobs 文件夹，尤其是尚未同步的资料。恢复仅支持整体覆盖，将清除 AI 解读并取消待确认操作。</p>
          <div className="row">
            <a className="btn btn-sm" href={api.exportUrl} download="startrail-backup.json">⬇ 导出备份（下载 JSON）</a>
            <button className="btn btn-sm" onClick={makeBackup}>在数据目录存一份备份</button>
          </div>
          <div className="mt12">
            <div className="small muted">本地备份（最近 {backups.length} 份）</div>
            {backups.length === 0 ? <div className="faint small mt8">还没有本地备份</div> : backups.slice(0, 8).map((b) => (
              <div key={b.name} className="row-between small" style={{ padding: '3px 0' }}><span>{b.name}</span><span className="faint">{fmtBytes(b.bytes)} · {b.modified}</span></div>
            ))}
          </div>
          <div className="mt12">
            <div className="small muted">从备份恢复（选择导出的 JSON 文件）</div>
            <input ref={fileRef} type="file" accept=".json,application/json" onChange={onFile} className="mt8" />
            {payload && <div className="faint small">已读取 {fmtBytes(payload.length)} 字符</div>}
            <div className="row mt8"><button className="btn btn-sm" disabled={!payload} onClick={doRestore}>用这个备份恢复</button><span className="faint small">恢复会整体替换当前数据（事务内完成）</span></div>
          </div>
        </div>

        <div className="card">
          <div className="card-head"><h3 className="card-title">重置</h3><span className="chip bad">不可撤销</span></div>
          <p className="muted small">重置会清除所选记录、个人目标及 AI 解读，并取消待确认操作。偏好、连接、授权、审计、本机原件及云端文件保留。建议先导出备份。</p>
          <div className="row mt12">
            <button className="btn btn-danger btn-sm" onClick={() => doReset('real')}>清空我的数据</button>
            <button className="btn btn-danger btn-sm" onClick={() => doReset('all')}>清空全部数据（含示例）</button>
          </div>
          <hr style={{ border: 0, borderTop: '1px solid var(--line)', margin: '16px 0' }} />
          <h4 className="card-title">关于星轨</h4>
          <p className="muted small mt8">{settings.app_name} v{settings.version} · 本地优先。配置云库后会上传登记的资料，AI 解读在你确认后发送所选统计。</p>
        </div>
      </div>
    </div>
  )
}
