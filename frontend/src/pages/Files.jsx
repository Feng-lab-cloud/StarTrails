import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { useApp, errText } from '../ctx'

function fmtSize(n) {
  const v = Number(n) || 0
  if (v < 1024) return v + ' B'
  if (v < 1048576) return (v / 1024).toFixed(1) + ' KB'
  return (v / 1048576).toFixed(1) + ' MB'
}

function fileToB64(file) {
  return new Promise((resolve, reject) => {
    const fr = new FileReader()
    fr.onload = () => { const s = String(fr.result || ''); resolve(s.slice(s.indexOf(',') + 1)) }
    fr.onerror = () => reject(new Error('读取本地文件失败'))
    fr.readAsDataURL(file)
  })
}

function textToB64(t) {
  const bytes = new TextEncoder().encode(t)
  let s = ''
  bytes.forEach((b) => { s += String.fromCharCode(b) })
  return btoa(s)
}

const STATE_CHIP = { synced: '🟢 已同步', pending: '⏳ 待上传', uploading: '🔄 传输中', failed: '⚠ 上传失败' }

export default function Files({query}) {
  const { scope, toast } = useApp()
  const [files, setFiles] = useState([])
  const [total, setTotal] = useState(0)
  const [fq, setFq] = useState({ q: '', subject: '', tag: '' })
  const [detail, setDetail] = useState(null)
  const [form, setForm] = useState({ name: '', subject: '', tags: '', description: '', text: '' })
  const [picked, setPicked] = useState(null)
  const [busy, setBusy] = useState(false)
  const newFileRef = useRef(null)
  const verFileRef = useRef(null)
  const [cloud, setCloud] = useState(null)
  const [cloudForm, setCloudForm] = useState({ url: '', username: '', password: '' })
  const [probe, setProbe] = useState(null)
  const [grades,setGrades] = useState([])
  const [grade,setGrade] = useState(query.get('grade') || '')
  const [people,setPeople] = useState([])
  const [selected,setSelected] = useState([])
  const [working,setWorking] = useState(false)
  const prefill = g => {
    setGrade(g?.id || '')
    setForm(f=>({...f,subject:g?.subject || '',tags:(g?.tags || []).join(', ')}))
  }
  useEffect(()=>{
    api.listGrades({scope}).then(r=>{ setGrades(r.items); if (grade) prefill(r.items.find(g=>g.id===grade)) }).catch(e=>toast(errText(e),'err'))
    api.listPeople({scope}).then(r=>setPeople(r.items)).catch(e=>toast(errText(e),'err'))
    if(query.get('id')) api.getFile(query.get('id')).then(setDetail).catch(e=>toast(errText(e),'err'))
  },[])

  const load = async () => {
    try { const r = await api.listFiles({ scope, ...fq }); setFiles(r.items || []); setTotal(r.total || 0) }
    catch (e) { toast(errText(e), 'err') }
  }
  const loadCloud = async () => {
    try { const c = await api.cloudConfig(); setCloud(c); setCloudForm({ url: c.url || '', username: c.username || '', password: '' }) }
    catch (e) { toast(errText(e), 'err') }
  }
  useEffect(() => { load() }, [scope]) // eslint-disable-line
  useEffect(() => { loadCloud() }, []) // eslint-disable-line

  const openDetail = async (id) => {
    if (detail && detail.id === id) { setDetail(null); return }
    try { setDetail(await api.getFile(id)) } catch (e) { toast(errText(e), 'err') }
  }
  const refreshDetail = async (id) => { try { setDetail(await api.getFile(id)) } catch {} ; load() }

  const onPickNew = async (e) => {
    const f = e.target.files?.[0]; if (!f) return
    setPicked(f)
    setForm((s) => ({ ...s, name: s.name || f.name }))
  }
  const submitFile = async (e) => {
    e.preventDefault()
    if (busy) return
    let b64 = ''
    try { b64 = picked ? await fileToB64(picked) : textToB64(form.text || '') }
    catch (err) { toast(errText(err), 'err'); return }
    if (!form.name.trim()) { toast('请填写资料名称', 'err'); return }
    if (!b64 && !form.text) { toast('请选择本地文件，或粘贴一段文本内容', 'err'); return }
    setBusy(true)
    try {
      const out = await api.createFile({
        name: form.name.trim(), content_base64: b64, grade_id:grade || null, person_ids:selected,
        mime: picked?.type || 'text/plain', subject: form.subject.trim(),
        tags: form.tags.split(',').map((s) => s.trim()).filter(Boolean), description: form.description.trim(),
      })
      toast(out.state==='synced'?'资料已同步并校验':'已保留本地副本，可在版本历史重试上传',out.state==='failed'?'err':'ok')
      setGrade('');setSelected([])
      setForm({ name: '', subject: '', tags: '', description: '', text: '' }); setPicked(null)
      if (newFileRef.current) newFileRef.current.value = ''
      await load(); setDetail(out);requestAnimationFrame(()=>document.getElementById(out.id)?.scrollIntoView({block:'center'}))
    } catch (err) { toast(errText(err), 'err') } finally { setBusy(false) }
  }

  const saveCloud = async (e) => {
    e.preventDefault()
    try {
      const body = { url: cloudForm.url, username: cloudForm.username }
      if (cloudForm.password !== '') body.password = cloudForm.password
      const c = await api.saveCloudConfig(body); setCloud(c); setCloudForm({ url: c.url || '', username: c.username || '', password: '' })
      toast('云盘连接已保存（密码不回显）')
    } catch (err) { toast(errText(err), 'err') }
  }
  const doProbe = async () => { try { const r = await api.probeCloud(); setProbe(r); toast(r.ok ? '云盘连接正常' : (r.message || '连接失败'), r.ok ? 'ok' : 'err') } catch (e) { toast(errText(e), 'err') } }
  const clearCloud = async () => { try { await api.clearCloudConfig(); await loadCloud(); toast('已清除云盘配置') } catch (e) { toast(errText(e), 'err') } }

  const addVersion = async (e) => {
    const f = e.target.files?.[0]; if (!f || !detail) return
    try {
      const b64 = await fileToB64(f)
      await api.addFileVersion(detail.id, { content_base64: b64, mime: f.type || detail.mime })
      toast('已添加新版本'); await refreshDetail(detail.id)
    } catch (err) { toast(errText(err), 'err') }
    if (verFileRef.current) verFileRef.current.value = ''
  }
  const versionAction = async (fn, msg) => { setWorking(true);try { const r = await fn(); const fail=r?.ok===false || r?.state==='failed'; toast(r?.message || (fail?'同步未完成，请检查云盘连接后重试':msg),fail?'err':'ok'); await refreshDetail(detail.id) } catch (e) { toast(errText(e), 'err') } finally {setWorking(false)} }

  return (
    <div>
      <div className="hero">
        <div className="eyebrow">LIBRARY · 云端资料库</div>
        <h1>资料库</h1>
        <p className="sub">资料先保存在本机。配置 WebDAV 后，登记资料会上传原件并回读校验。</p>
      </div>

      <div className="card">
        <div className="card-head"><h3 className="card-title">☁ 云盘连接（WebDAV）</h3>
          <span className="hint">{cloud?.configured ? '已配置' : '未配置'}</span></div>
        <form className="form-grid" onSubmit={saveCloud}>
          <div className="field"><label>云盘地址</label><input className="input" value={cloudForm.url} onChange={(e) => setCloudForm({ ...cloudForm, url: e.target.value })} placeholder="http://127.0.0.1:8080/dav" /></div>
          <div className="field"><label>用户名</label><input className="input" value={cloudForm.username} onChange={(e) => setCloudForm({ ...cloudForm, username: e.target.value })} autoComplete="off" /></div>
          <div className="field"><label>密码 {cloud?.password_set ? '（已保存，不回显；留空表示不改）' : ''}</label><input className="input" type="password" value={cloudForm.password} onChange={(e) => setCloudForm({ ...cloudForm, password: e.target.value })} autoComplete="new-password" /></div>
          <div className="row"><button className="btn btn-primary btn-sm">保存连接</button><button type="button" className="btn btn-ghost btn-sm" onClick={doProbe}>检测连接</button><button type="button" className="btn btn-ghost btn-sm" onClick={clearCloud}>清除</button></div>
        </form>
        {probe && <p className="small mt8">检测结果：{probe.ok ? '✅ ' + (probe.message || '连接正常') : '⚠ ' + (probe.message || '失败')}</p>}
        <p className="faint small">密码由 Windows 凭据管理器保管。更换地址或用户名请重新输入密码，外部地址需要 HTTPS。</p>
      </div>

      <div className="card mt16">
        <div className="card-head"><h3 className="card-title">＋ 登记一份资料</h3></div>
        <form onSubmit={submitFile}>
          <label className="field">关联测验<select className="select" value={grade} onChange={e=>prefill(grades.find(g=>g.id===e.target.value))}><option value="">不关联</option>{grades.map(g=><option key={g.id} value={g.id}>{g.subject} · {g.exam_name} · {g.exam_date}</option>)}</select></label>
          <div className="row mt8">{people.map(p=><label key={p.id} className="chip"><input type="checkbox" checked={selected.includes(p.id)} onChange={e=>setSelected(e.target.checked?[...selected,p.id]:selected.filter(id=>id!==p.id))}/>{p.name}</label>)}</div>
          <div className="form-grid">
            <div className="field"><label>资料名称</label><input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="例如 函数的单调性笔记" /></div>
            <div className="field"><label>科目</label><input className="input" value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} placeholder="数学" /></div>
            <div className="field"><label>标签（逗号分隔）</label><input className="input" value={form.tags} onChange={(e) => setForm({ ...form, tags: e.target.value })} placeholder="函数, 笔记" /></div>
            <div className="field"><label>选择本地文件</label><input ref={newFileRef} type="file" onChange={onPickNew} /></div>
          </div>
          <div className="field"><label>说明</label><input className="input" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} placeholder="这份资料讲了什么" /></div>
          <div className="field"><label>或粘贴文本内容</label><textarea className="textarea" rows={2} value={form.text} onChange={(e) => setForm({ ...form, text: e.target.value })} placeholder="没有文件时，把文本直接粘在这里" /></div>
          <div className="row mt8"><button className="btn btn-primary" disabled={busy}>{busy ? '保存与校验中…' : '登记资料'}</button>{picked && <span className="faint small">已选：{picked.name}（{fmtSize(picked.size)}）</span>}</div>
        </form>
      </div>

      <div className="section-title mt16"><h2>我的资料</h2><span className="hint">{total} 份 · {scope === 'sample' ? '虚构示例' : '我的数据'}</span></div>
      <div className="row">
        <input className="input" style={{ maxWidth: 220 }} value={fq.q} onChange={(e) => setFq({ ...fq, q: e.target.value })} placeholder="搜名称 / 说明 / 标签" aria-label="资料搜索" />
        <input className="input" style={{ maxWidth: 140 }} value={fq.subject} onChange={(e) => setFq({ ...fq, subject: e.target.value })} placeholder="科目" />
        <input className="input" style={{ maxWidth: 140 }} value={fq.tag} onChange={(e) => setFq({ ...fq, tag: e.target.value })} placeholder="标签" />
        <button className="btn btn-ghost btn-sm" onClick={load}>筛选</button>
      </div>

      {files.length === 0 && <div className="card mt16"><div className="empty"><div className="big" aria-hidden="true">✦</div>还没有资料。可以先「登记一份资料」，或到设置里加载虚构示例。</div></div>}
      <div className="stack mt16">
        {files.map((f) => (
          <div key={f.id} id={f.id} className="card" style={{ padding: '12px 16px' }}>
            <div className="row-between">
              <div><b>{f.name}</b> <span className="chip cyan">{f.subject || '未分类'}</span> <span className="chip">{STATE_CHIP[f.state] || f.state}</span></div>
              <div className="row">
                <a className="btn btn-ghost btn-sm" href={api.fileDownloadUrl(f.id)} target="_blank" rel="noreferrer">下载</a>
                <button className="btn btn-ghost btn-sm" onClick={() => openDetail(f.id)}>{detail?.id === f.id ? '收起' : '版本与关联'}</button>
              </div>
            </div>
            <div className="tl-meta"><span>{f.id}</span><span>{fmtSize(f.size)}</span><span>{f.mime}</span>{f.tags?.map((t) => <span className="chip" key={t}>{t}</span>)}</div>
            {f.description && <div className="small muted mt8">{f.description}</div>}
            {detail?.id === f.id && (
              <div className="mt8" style={{ borderTop: '1px solid rgba(148,163,255,.18)', paddingTop: 10 }}>
                <div className="row-between"><b className="small">版本历史（{detail.versions?.length || 0}）</b>
                  <label className="btn btn-ghost btn-sm">＋ 新版本<input ref={verFileRef} type="file" style={{ display: 'none' }} onChange={addVersion} /></label></div>
                {detail.versions?.map((v) => (
                  <div key={v.id} className="tl-meta" style={{ alignItems: 'center', padding: '5px 0' }}>
                    <span>v{v.version_no}</span><span>{STATE_CHIP[v.state] || v.state}</span><span>{fmtSize(v.size)}</span>
                    <span className="faint">尝试 {v.attempts} 次</span>
                    {v.error && <span className="small" style={{ color: '#fda4af' }}>{v.error}</span>}
                    <a className="btn btn-ghost btn-sm" href={api.fileDownloadUrl(detail.id, v.id)} target="_blank" rel="noreferrer">下载</a>
                    {v.state!=='synced' && <button className="btn btn-ghost btn-sm" disabled={working} onClick={() => versionAction(() => api.retryFileVersion(detail.id, v.id), '已重试上传')}>{working?'传输中…':'重试上传'}</button>}
                    <button className="btn btn-ghost btn-sm" onClick={() => versionAction(() => api.verifyFileVersion(detail.id, v.id), '校验完成')}>校验云副本</button>
                    {v.state === 'synced' && <button disabled={working||!cloud?.configured} className="btn btn-ghost btn-sm" onClick={() => {if(window.confirm(`删除「${detail.name}」v${v.version_no} 云端副本？\n${cloud.url}\n保留本地记录和 ${detail.links.length} 项关联。若本地缺少原件，删除后将无法下载。`)) versionAction(() => api.deleteRemoteVersion(detail.id, v.id), '已删除云端副本')}}>删云端副本</button>}
                  </div>
                ))}
                <div className="faint small">SHA-256：{detail.versions?.[detail.versions.length - 1]?.sha256 || '—'}</div>
                {detail.links?.length > 0 && <div className="small mt8">关联：{detail.links.map((l) => <a key={l.id || l.other_id} className="chip cyan" href={'#/record?id=' + (l.other_id || l.otherId || '')}>{l.other_id || l.otherId || l.label}</a>)}</div>}
                <div className="row mt12"><a href={'#/record?id='+detail.id}>管理关联</a><a className="btn btn-primary btn-sm" href={'#/calendar?file='+detail.id+'&grade='+(detail.links.find(l=>l.other_kind==='grade')?.other_id || '')}>安排复习</a></div>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
