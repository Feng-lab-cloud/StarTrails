import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Archive, ArrowDownToLine, Check, ChevronLeft, ChevronRight, Download, File as FileIcon, FileImage, FileSpreadsheet, FileText, FolderLock, LockKeyhole, Minus, Plus, RefreshCw, Search, ShieldCheck, Sparkles, Trash2, Upload, X } from '../components/ArchiveIcons'
import Modal from '../components/Modal'
import { api, apiBlob } from '../api'
import { useApp } from '../ctx'

const KINDS = {
  personal: { label: '个人档案馆', en: 'PERSONAL ARCHIVE', short: '个人馆', intro: '安放你的成长证据与私人原件', desc: '只属于你的私密空间，将学习、生活与成长的珍贵底稿妥帖收存。' },
  class: { label: '班级档案馆', en: 'CLASS ARCHIVE', short: '班级馆', intro: '让共同的班级记忆有迹可循', desc: '为班级建立独立的资料馆。班规、课表、活动记录与珍贵影像，各有归处。' },
}
const CATEGORIES = [
  { id: 'study', label: '学习资料' }, { id: 'notes', label: '笔记手稿' }, { id: 'exam', label: '试卷习题' },
  { id: 'certificate', label: '证书奖状' }, { id: 'other', label: '其他馆藏' },
]
const ACCEPT = '.pdf,.doc,.docx,.xls,.xlsx,.csv,.txt,.md,.png,.jpg,.jpeg,.webp,.gif,.bmp,.avif,.tif,.tiff,.heic,.heif'
const MAX_BYTES = 25 * 1024 * 1024
const EXT_LABEL = { pdf: 'PDF', docx: 'DOCX', doc: 'DOC', xlsx: 'XLSX', xls: 'XLS', csv: 'CSV', txt: 'TXT', md: 'Markdown', png: 'PNG', jpg: 'JPEG', jpeg: 'JPEG', webp: 'WebP', gif: 'GIF', bmp: 'BMP', avif: 'AVIF', tif: 'TIFF', tiff: 'TIFF', heic: 'HEIC', heif: 'HEIF' }

function extOf(name = '') { return name.toLowerCase().split('.').pop() || '' }
function fmtSize(n = 0) { return n >= 1048576 ? `${(n / 1048576).toFixed(n >= 10485760 ? 0 : 1)} MB` : n >= 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${n} B` }
function fmtDate(iso = '') {
  const d = new Date(iso); if (Number.isNaN(d.getTime())) return ''
  return `${d.getFullYear()}.${String(d.getMonth() + 1).padStart(2, '0')}.${String(d.getDate()).padStart(2, '0')}`
}
function fmtTime(iso = '') {
  const d = new Date(iso); if (Number.isNaN(d.getTime())) return ''
  return `${fmtDate(iso)} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}
function catLabel(id) { return CATEGORIES.find(c => c.id === id)?.label || '其他馆藏' }
function errorText(e) { return e?.message || String(e) }
function DocGlyph({ ext, small = false }) {
  const e = extOf(ext)
  const kind = ['png', 'jpg', 'jpeg', 'webp', 'gif', 'bmp', 'avif', 'tif', 'tiff', 'heic', 'heif'].includes(e) ? 'image' : e === 'pdf' ? 'pdf' : ['xlsx', 'xls', 'csv'].includes(e) ? 'sheet' : ['doc', 'docx', 'txt', 'md'].includes(e) ? 'text' : 'file'
  return <span className={`ap-file-glyph ${kind}${small ? ' small' : ''}`} aria-hidden="true">
    {kind === 'image' ? <FileImage size={small ? 17 : 25} /> : kind === 'sheet' ? <FileSpreadsheet size={small ? 17 : 25} /> : kind === 'text' ? <FileText size={small ? 17 : 25} /> : kind === 'pdf' ? <FileText size={small ? 17 : 25} /> : <FileIcon size={small ? 17 : 25} />}
    <span>{EXT_LABEL[e] || 'FILE'}</span>
  </span>
}
function Lock({ size = 14 }) { return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="5" y="10.5" width="14" height="10" rx="2.5"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/><circle cx="12" cy="15.5" r="1.1" fill="currentColor" stroke="none"/><path d="M12 15.5v2"/></svg> }
function Spinner({ label = '正在读取…' }) { return <div className="ap-state"><span className="ap-spinner" aria-hidden="true"/><p>{label}</p></div> }
function EmptyCollectionArt() {
  return <svg className="ap-empty-art" viewBox="0 0 240 148" fill="none" aria-hidden="true">
    <defs><linearGradient id="ae-fill" x1="60" y1="44" x2="180" y2="132" gradientUnits="userSpaceOnUse"><stop stopColor="#b9c9ff" stopOpacity=".19"/><stop offset="1" stopColor="#7869d8" stopOpacity=".07"/></linearGradient></defs>
    <ellipse cx="120" cy="125" rx="92" ry="12" fill="#5361b3" opacity=".12"/>
    <circle cx="120" cy="77" r="59" stroke="#8fa4ea" strokeOpacity=".30"/><ellipse cx="120" cy="77" rx="76" ry="24" transform="rotate(-22 120 77)" stroke="#9baded" strokeOpacity=".27"/>
    <path d="m50 56 1.4 3.8 3.8 1.4-3.8 1.4L50 66.4l-1.4-3.8-3.8-1.4 3.8-1.4z" fill="#d8c6ff"/><circle cx="184" cy="43" r="2" fill="#9edfe0"/><circle cx="194" cy="99" r="1.5" fill="#d8c6ff"/><circle cx="70" cy="106" r="1.5" fill="#fff" opacity=".8"/>
    <path d="M74 48c21-17 56-18 82-4" stroke="#a8bbfc" strokeOpacity=".5" strokeDasharray="2 5" strokeLinecap="round"/>
    <g transform="translate(72 36)"><rect x="12" y="35" width="78" height="50" rx="10" fill="url(#ae-fill)" stroke="#a7bafa" strokeOpacity=".7"/><path d="M12 46a10 10 0 0 1 10-10h58a10 10 0 0 1 10 10v8H12z" fill="#8ca4ee" fillOpacity=".18" stroke="#b5c5ff" strokeOpacity=".55"/><path d="M12 54h78" stroke="#c1d0ff" strokeOpacity=".35"/><rect x="40" y="65" width="22" height="4" rx="2" fill="#c5d1ff" fillOpacity=".8"/><path d="m48 15 1.8 4.7 4.7 1.8-4.7 1.8L48 28l-1.8-4.7-4.7-1.8 4.7-1.8z" fill="#d9cfff"/></g>
  </svg>
}
function VaultArt({ kind = 'personal', wide = false }) {
  return <div className={`ap-vault-art ${kind}${wide ? ' wide' : ''}`} aria-hidden="true">
    <svg viewBox="0 0 340 190" fill="none">
      <defs>
        <radialGradient id={`va-${kind}-${wide}`} cx=".5" cy=".5" r=".5"><stop stopColor={kind === 'class' ? '#87bfe6' : '#b3a8ee'} stopOpacity=".32"/><stop offset="1" stopColor={kind === 'class' ? '#5b85bb' : '#8c78ca'} stopOpacity="0"/></radialGradient>
        <linearGradient id={`vb-${kind}-${wide}`} x1="0" y1="0" x2="1" y2="1"><stop stopColor="#e6ebff" stopOpacity=".2"/><stop offset="1" stopColor="#9dabec" stopOpacity=".035"/></linearGradient>
        <filter id={`vg-${kind}-${wide}`} x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="6"/></filter>
      </defs>
      <circle cx="228" cy="84" r="83" fill={`url(#va-${kind}-${wide})`}/>
      <g stroke={kind === 'class' ? '#a9cef0' : '#c7baf3'} strokeOpacity=".23"><circle cx="228" cy="84" r="69"/><ellipse cx="228" cy="84" rx="96" ry="32" transform="rotate(-29 228 84)"/><ellipse cx="228" cy="84" rx="105" ry="45" transform="rotate(32 228 84)"/></g>
      <path d="M75 121C116 42 245 28 302 59" stroke={kind === 'class' ? '#a4d2fa' : '#cdbbfa'} strokeOpacity=".55" strokeWidth="2" strokeLinecap="round"/><path d="M285 40c14 13 22 28 29 47l-21-9M125 53l-31 2 12-26" stroke="#e6d7ad" strokeOpacity=".66" strokeLinecap="round" strokeLinejoin="round"/>
      <g fill="#e8e4ff"><circle cx="68" cy="47" r="2.2"/><circle cx="292" cy="118" r="2"/><circle cx="180" cy="26" r="1.5"/><circle cx="322" cy="38" r="1.3"/><circle cx="39" cy="105" r="1.1"/><path d="m103 25 1.5 4.2 4.2 1.5-4.2 1.5-1.5 4.2-1.5-4.2-4.2-1.5 4.2-1.5z" fill="#d5c9ff"/><path d="m300 100 1 3 3 1-3 1-1 3-1-3-3-1 3-1z" fill="#b9e2ef"/></g>
      <ellipse cx="208" cy="150" rx="112" ry="13" fill="#7284d1" opacity=".19" filter={`url(#vg-${kind}-${wide})`}/>
      <g><path d="M97 75 213 56l34 91-115 23z" fill={`url(#vb-${kind}-${wide})`} stroke={kind === 'class' ? '#a6cbf3' : '#bfb3f0'} strokeOpacity=".45" strokeWidth="1.2"/><path d="M112 66 222 49l32 85-110 21z" fill={`url(#vb-${kind}-${wide})`} stroke="#c6d5ff" strokeOpacity=".4"/><rect x="130" y="79" width="97" height="80" rx="12" transform="rotate(-8 130 79)" fill="#141d39" fillOpacity=".66" stroke={kind === 'class' ? '#a6cbf3' : '#c4b7ef'} strokeOpacity=".65" strokeWidth="1.4"/><g transform="translate(144 90) rotate(-8)"><rect x="0" y="0" width="70" height="52" rx="9" fill="#b9c4f4" fillOpacity=".09" stroke="#c4d0fb" strokeOpacity=".55"/><path d="M0 14a9 9 0 0 1 9-9h52a9 9 0 0 1 9 9v7H0z" fill="#b9c4f4" fillOpacity=".17"/><path d="M0 21h70" stroke="#d0d8ff" strokeOpacity=".4"/><rect x="26" y="31" width="20" height="4" rx="2" fill="#d8ddff" fillOpacity=".7"/><path d="M35-9 37-4.2 42-2l-5 2-2 5-2-5-5-2 5-2z" fill="#e4d8ff"/></g></g>
      {kind === 'class' && <g transform="translate(167 121) rotate(-8)"><circle cx="-4" cy="-10" r="9" fill="#213257" stroke="#b1d7ff"/><circle cx="17" cy="-12" r="8" fill="#25365d" stroke="#b1d7ff"/><path d="M-20 10c0-12 8-17 17-17s17 6 17 17M7 10c1-8 5-12 11-12s12 5 13 12" fill="#263a63" stroke="#b1d7ff" strokeLinejoin="round"/></g>}
    </svg>
  </div>
}
function HeroArt() {
  return <div className="ap-hero-art" aria-hidden="true"><svg viewBox="0 0 420 260" fill="none">
    <defs><radialGradient id="ah-neb" cx=".55" cy=".47" r=".51"><stop stopColor="#7284ce" stopOpacity=".31"/><stop offset=".55" stopColor="#6f65ba" stopOpacity=".12"/><stop offset="1" stopOpacity="0"/></radialGradient><linearGradient id="ah-vault" x1="160" y1="86" x2="300" y2="200"><stop stopColor="#c5d2fc" stopOpacity=".24"/><stop offset="1" stopColor="#a393e8" stopOpacity=".07"/></linearGradient><linearGradient id="ah-beam" x1="0" x2="1" y1="0" y2="0"><stop stopColor="#e8dab7" stopOpacity="0"/><stop offset=".45" stopColor="#e8dab7" stopOpacity=".38"/><stop offset="1" stopColor="#e8dab7" stopOpacity="0"/></linearGradient><filter id="ah-blur"><feGaussianBlur stdDeviation="9"/></filter></defs>
    <circle cx="235" cy="120" r="150" fill="url(#ah-neb)"/>
    <g stroke="#a8b9ed" strokeOpacity=".22"><ellipse cx="240" cy="125" rx="192" ry="53" transform="rotate(-25 240 125)"/><ellipse cx="240" cy="125" rx="168" ry="70" transform="rotate(24 240 125)"/><circle cx="240" cy="125" r="107" strokeDasharray="1 8" strokeOpacity=".37"/></g>
    <g fill="#e4e8ff"><circle cx="56" cy="68" r="1.5"/><circle cx="92" cy="35" r="2.1"/><circle cx="154" cy="48" r="1"/><circle cx="361" cy="65" r="1.8"/><circle cx="387" cy="128" r="1.2"/><circle cx="313" cy="36" r="1.1"/><circle cx="40" cy="131" r="1.2"/><circle cx="90" cy="169" r="1.5"/><circle cx="346" cy="188" r="1.3"/></g>
    <path d="M58 146C112 65 263 20 348 45" stroke="url(#ah-beam)" strokeWidth="1.3"/><path d="m327 42 22 2-5-15" stroke="#e7d8b6" strokeOpacity=".58" strokeLinecap="round" strokeLinejoin="round"/><path d="M371 143C332 189 234 211 168 193" stroke="url(#ah-beam)" strokeOpacity=".5" strokeLinecap="round"/><circle cx="363" cy="165" r="3" fill="#191d42" stroke="#ead9b1" strokeOpacity=".9" strokeWidth="1.6"/>
    <g transform="translate(230 123) rotate(-7) translate(-59 -65)"><path d="M10 30a10 10 0 0 1 10-10h78a10 10 0 0 1 10 10v21H10z" fill="url(#ah-vault)" stroke="#bfd0fa" strokeOpacity=".62" strokeWidth="1.3"/><path d="M10 44h98" stroke="#d3dcff" strokeOpacity=".32"/><path d="M0 107V46a9 9 0 0 1 9-9h100a9 9 0 0 1 9 9v61a12 12 0 0 1-12 12H12A12 12 0 0 0 0 107z" fill="#192442" fillOpacity=".9" stroke="#bdd1fa" strokeOpacity=".62" strokeWidth="1.3"/><path d="M14 38h90" stroke="#dbe2ff" strokeOpacity=".18"/><g transform="translate(44 48)"><rect x="4" y="16" width="28" height="22" rx="6" fill="#9cb1ee" fillOpacity=".16" stroke="#c5d2ff"/><path d="M11 16v-4a7 7 0 0 1 14 0v4" stroke="#d2dcff" strokeWidth="1.8"/><circle cx="18" cy="26" r="1.7" fill="#ecdcb7"/><path d="M18 27v4" stroke="#ecdcb7" strokeWidth="1.6"/></g></g>
    <g transform="translate(264 52)"><path d="m18 0 3.4 12.6L34 16l-12.6 3.4L18 32l-3.4-12.6L2 16l12.6-3.4z" fill="#d6c7ef" fillOpacity=".94"/><path d="m18 8 1.8 6.2L26 16l-6.2 1.8L18 24l-1.8-6.2L10 16l6.2-1.8z" fill="#f0e8fb" fillOpacity=".85"/></g>
    <g transform="translate(82 74) rotate(-7) scale(.9)"><path d="M0 46 86 8l120 29L136 76z" fill="#93a8df" fillOpacity=".1" stroke="#c0cff5" strokeOpacity=".42"/><path d="M0 46v18l136 30V66" fill="#5a6aa4" fillOpacity=".13" stroke="#c0cff5" strokeOpacity=".32"/><path d="M136 76v18l70-39V37" fill="#3e4e88" fillOpacity=".2" stroke="#c0cff5" strokeOpacity=".32"/><path d="m33 46 49-16 76 18-51 17z" fill="#c8d4fa" fillOpacity=".13"/><path d="m100 54 21 5m-28-1 8 2" stroke="#dfe5ff" strokeOpacity=".36"/></g>
    <g fill="#d9e2ff"><path d="m349 94 1.8 5.3 5.3 1.8-5.3 1.8-1.8 5.3-1.8-5.3-5.3-1.8 5.3-1.8z" opacity=".85"/><path d="m197 183 1.4 4 4 1.4-4 1.4-1.4 4-1.4-4-4-1.4 4-1.4z" opacity=".72"/><circle cx="70" cy="108" r="2" opacity=".8"/><circle cx="123" cy="188" r="1.4" opacity=".5"/></g>
  </svg></div>
}

function CreateVaultModal({ kind, onClose, onCreated }) {
  const [name, setName] = useState(kind === 'class' ? '我的班级' : '')
  const [desc, setDesc] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const inputRef = useRef(null)
  useEffect(() => { inputRef.current?.focus() }, [])
  async function submit(e) {
    e?.preventDefault(); const n = name.trim()
    if (!n) { setError('给它一个名字，方便以后找到这段记忆。'); inputRef.current?.focus(); return }
    if (n.length > 30) { setError('名称请控制在 30 个字以内。'); inputRef.current?.focus(); return }
    setBusy(true); setError('')
    try { const v = await api.createArchiveVault({ kind, name: n, description: desc.trim() }); onCreated(v) }
    catch (err) { setError(errorText(err)) } finally { setBusy(false) }
  }
  return <Modal title={`建立${KINDS[kind].short}`} onClose={() => !busy && onClose()} className="ap-modal">
    <form className="ap-form" onSubmit={submit}>
      <div className="ap-form-lead"><span className={`ap-form-seal ${kind}`}><FolderLock size={24}/></span><div><strong>{kind === 'class' ? '为一段共同的时光留档' : '为一段独特的经历留档'}</strong><p>每个馆都有独立的名称与资料，可随时按需建立。</p></div></div>
      <label>档案馆名称<span className="ap-required">*</span><input ref={inputRef} className="input" value={name} onChange={e => { setName(e.target.value); setError('') }} maxLength={30} placeholder={kind === 'class' ? '例如：智能二班 · 2026' : '例如：大学四年'} disabled={busy}/><span className="ap-count">{name.length}/30</span></label>
      <label>一句话介绍<small>选填，写给未来的自己或同学</small><textarea className="input ap-textarea" value={desc} onChange={e => setDesc(e.target.value)} maxLength={120} placeholder="这里收藏着什么？" rows={3} disabled={busy}/></label>
      {error && <p className="ap-error" role="alert">{error}</p>}
      <div className="ap-form-actions"><button type="button" className="btn btn-ghost" onClick={onClose} disabled={busy}>取消</button><button type="submit" className="btn btn-primary" disabled={busy}>{busy ? '正在建立…' : '建立档案馆'}<Sparkles size={15}/></button></div>
    </form>
  </Modal>
}

function AddDocumentModal({ vault, dropped, onClose, onFinished }) {
  const [files, setFiles] = useState([])
  const [title, setTitle] = useState('')
  const [category, setCategory] = useState('study')
  const [tags, setTags] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [progress, setProgress] = useState({ done: 0, total: 0, current: '', pct: 0 })
  const [errors, setErrors] = useState([])
  const [success, setSuccess] = useState(0)
  const inputRef = useRef(null)
  const aliveRef = useRef(true)
  useEffect(() => () => { aliveRef.current = false }, [])
  useEffect(() => { if (dropped?.length) acceptFiles(dropped) }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const single = files.length === 1
  function acceptFiles(list) {
    const incoming = Array.from(list || [])
    if (!incoming.length) return
    const next = []; const problems = []
    for (const f of incoming) {
      if (files.some(x => x.name === f.name && x.size === f.size) || next.some(x => x.name === f.name && x.size === f.size)) { problems.push(`${f.name}：已在待导入列表中`); continue }
      if (f.size > MAX_BYTES) { problems.push(`${f.name}：超过 25 MB 上限`); continue }
      if (f.size === 0) { problems.push(`${f.name}：文件内容为空`); continue }
      if (!ACCEPT.split(',').includes('.' + extOf(f.name))) { problems.push(`${f.name}：暂不支持此文件格式`); continue }
      if (files.length + next.length >= 10) { problems.push('单次最多导入 10 个文件'); break }
      next.push(f)
    }
    if (next.length) setFiles(prev => [...prev, ...next])
    setErrors(problems)
  }
  async function submit(e) {
    e?.preventDefault()
    if (!files.length) { setErrors(['请先选择要存入的资料。']); return }
    setBusy(true); setErrors([]); setSuccess(0)
    let ok = 0; const failed = []
    for (let i = 0; i < files.length; i++) {
      const f = files[i]
      setProgress({ done: i, total: files.length, current: f.name, pct: 0 })
      const form = new FormData()
      form.append('file', f, f.name)
      if (files.length === 1 && title.trim()) form.append('title', title.trim())
      form.append('category', category); form.append('tags', tags.trim()); form.append('note', note.trim())
      try {
        await api.uploadArchiveDocument(vault.id, form, pct => { if (aliveRef.current) setProgress(p => ({ ...p, pct })) })
        ok++
      } catch (err) { failed.push(`${f.name}：${errorText(err)}`) }
      if (!aliveRef.current) return
    }
    setBusy(false); setSuccess(ok)
    if (ok) window.dispatchEvent(new Event('startrail:change'))
    if (!failed.length) { onFinished(ok); return }
    setErrors(failed); setFiles(files.filter(f => !failed.some(x => x.startsWith(f.name + '：'))))
  }
  const close = () => { if (!busy) onClose() }
  return <Modal title="存入资料" onClose={close} wide className="ap-modal ap-add-modal">
    <form className="ap-form ap-upload-form" onSubmit={submit}>
      <div className="ap-upload-context"><span className={`ap-seal-mini ${vault.kind}`}><FolderLock size={15}/></span><span>存入</span><strong>{vault.name}</strong><span className="ap-context-tail"><Lock/>仅本机登录空间可见</span></div>
      <div className={`ap-drop ${dragging ? 'dragging' : ''}`} onDragOver={e => { e.preventDefault(); if (!busy) setDragging(true) }} onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget)) setDragging(false) }} onDrop={e => { e.preventDefault(); setDragging(false); if (!busy) acceptFiles(e.dataTransfer.files) }}>
        <input ref={inputRef} type="file" multiple accept={ACCEPT} hidden onChange={e => { acceptFiles(e.target.files); e.target.value = '' }} disabled={busy} aria-label="选择要存入的资料"/>
        {!files.length ? <button type="button" className="ap-drop-main" onClick={() => inputRef.current?.click()} disabled={busy}><span className="ap-drop-icon"><ArrowDownToLine size={24}/></span><strong>把资料拖到这里，或点击选择</strong><small>支持 PDF、Office 文档、图片、文本与表格 · 单个不超过 25 MB</small></button> : <>
          <div className="ap-drop-heading"><span><Check size={14}/>已选择 {files.length} 个文件</span><button type="button" className="ap-link" onClick={() => inputRef.current?.click()} disabled={busy}>继续添加</button></div>
          <ul className="ap-file-list">{files.map(f => <li key={f.name + f.size}><DocGlyph ext={f.name} small/><span className="ap-file-name" title={f.name}>{f.name}<small>{fmtSize(f.size)}</small></span>{!busy && <button type="button" className="ap-icon-btn" aria-label={`移除 ${f.name}`} onClick={() => setFiles(files.filter(x => x !== f))}><X size={15}/></button>}{busy && progress.current === f.name && <span className="ap-file-pct">{progress.pct}%</span>}</li>)}</ul>
        </>}
      </div>
      {!files.length && <button type="button" className="ap-drop-alt" onClick={() => inputRef.current?.click()} disabled={busy}>浏览本机文件</button>}
      <div className="ap-meta-grid">
        <label className="ap-span-two">资料标题{single ? <small>选填，不填则使用文件名</small> : <small>多文件导入时，每份资料以各自文件名命名</small>}<input className="input" value={single ? title : ''} onChange={e => setTitle(e.target.value)} maxLength={120} placeholder={single ? (files[0]?.name.replace(/\.[^.]+$/, '') || '例如：高等数学 · 期中复习手稿') : files.length ? '将分别保留各自的文件名' : '选择文件后可填写标题'} disabled={busy || !single}/></label>
        <label>馆藏分类<select className="input" value={category} onChange={e => setCategory(e.target.value)} disabled={busy}>{CATEGORIES.map(c => <option key={c.id} value={c.id}>{c.label}</option>)}</select></label>
        <label>标签<small>选填 · 用逗号或空格分隔</small><input className="input" value={tags} onChange={e => setTags(e.target.value)} maxLength={160} placeholder="如：高数，期末，手写" disabled={busy}/></label>
        <label className="ap-span-two">写给以后的备注<small>选填</small><textarea className="input ap-textarea" value={note} onChange={e => setNote(e.target.value)} maxLength={500} rows={2} placeholder="这份资料背后的故事，或希望未来查阅时记住的事…" disabled={busy}/></label>
      </div>
      {busy && <div className="ap-progress" role="status" aria-live="polite"><div className="ap-progress-top"><span>正在封存 {progress.current}</span><strong>{progress.done + 1} / {progress.total} · {progress.pct}%</strong></div><div className="ap-progress-track"><span style={{ width: `${progress.pct}%` }}/></div><small>请保持页面开启，上传完成后将自动生成安全预览。</small></div>}
      {errors.length > 0 && <div className="ap-error-box" role="alert"><strong>{success ? `已存入 ${success} 份，以下文件未能导入` : '还不能存入这些资料'}</strong><ul>{errors.map((e, i) => <li key={i}>{e}</li>)}</ul></div>}
      <div className="ap-form-actions ap-between"><span className="ap-safe-note"><ShieldCheck size={15}/>原始文件仅保存在本机私密域</span><div><button type="button" className="btn btn-ghost" onClick={close} disabled={busy}>取消</button><button type="submit" className="btn btn-primary" disabled={busy || !files.length}>{busy ? '正在封存…' : `存入${files.length ? ` ${files.length} 份资料` : '资料'}`}<ArrowDownToLine size={15}/></button></div></div>
    </form>
  </Modal>
}

function EditDocumentModal({ doc, onClose, onChanged, onDeleted }) {
  const [title, setTitle] = useState(doc.title); const [category, setCategory] = useState(doc.category); const [tags, setTags] = useState((doc.tags || []).join('，')); const [note, setNote] = useState(doc.note || '')
  const [busy, setBusy] = useState(false); const [error, setError] = useState(''); const [confirming, setConfirming] = useState(false)
  async function save(e) {
    e?.preventDefault()
    if (!title.trim()) { setError('资料标题不能为空。'); return }
    setBusy(true); setError('')
    try { await api.patchArchiveDocument(doc.id, { title: title.trim(), category, tags, note }); onChanged() }
    catch (err) { setError(errorText(err)); setBusy(false) }
  }
  async function remove() {
    setBusy(true); setError('')
    try { await api.deleteArchiveDocument(doc.id); onDeleted(doc.id) }
    catch (err) { setError(errorText(err)); setBusy(false); setConfirming(false) }
  }
  return <Modal title="整理馆藏信息" onClose={() => !busy && onClose()} className="ap-modal">
    <form className="ap-form" onSubmit={save}>
      <div className="ap-edit-file"><DocGlyph ext={doc.filename}/><div><strong>{doc.filename}</strong><small>{EXT_LABEL[extOf(doc.filename)] || extOf(doc.filename).toUpperCase()} · {fmtSize(doc.size)} · 封存于 {fmtTime(doc.created_at)}</small></div></div>
      <label>资料标题<span className="ap-required">*</span><input className="input" value={title} onChange={e => { setTitle(e.target.value); setError('') }} maxLength={120} disabled={busy}/></label>
      <div className="ap-form-row"><label>馆藏分类<select className="input" value={category} onChange={e => setCategory(e.target.value)} disabled={busy}>{CATEGORIES.map(c => <option key={c.id} value={c.id}>{c.label}</option>)}</select></label><label>标签<small>逗号或空格分隔</small><input className="input" value={tags} onChange={e => setTags(e.target.value)} maxLength={160} disabled={busy}/></label></div>
      <label>备注<textarea className="input ap-textarea" value={note} onChange={e => setNote(e.target.value)} maxLength={500} rows={3} placeholder="写下这份资料的来历或用途…" disabled={busy}/></label>
      {error && <p className="ap-error" role="alert">{error}</p>}
      {confirming ? <div className="ap-delete-confirm" role="alertdialog" aria-label="确认删除馆藏"><div><strong>确定永久删除这份馆藏？</strong><p>「{doc.title}」的原文、预览与检索记录将一并移除，无法恢复。</p></div><div className="ap-form-actions"><button type="button" className="btn btn-ghost" disabled={busy} onClick={() => setConfirming(false)}>保留它</button><button type="button" className="btn btn-danger" disabled={busy} onClick={remove}><Trash2 size={14}/>{busy ? '正在删除…' : '确认删除'}</button></div></div> : <div className="ap-form-actions ap-between"><button type="button" className="btn btn-ghost ap-delete-link" onClick={() => setConfirming(true)} disabled={busy}><Trash2 size={14}/>删除馆藏</button><div><button type="button" className="btn btn-ghost" onClick={onClose} disabled={busy}>取消</button><button type="submit" className="btn btn-primary" disabled={busy}>{busy ? '保存中…' : '保存修改'}</button></div></div>}
    </form>
  </Modal>
}

function ArchivePreview({ doc, onClose, toast }) {
  const [info, setInfo] = useState(null); const [error, setError] = useState(''); const [src, setSrc] = useState(''); const [loadingFile, setLoadingFile] = useState(false); const [page, setPage] = useState(1); const [zoom, setZoom] = useState(1); const [sheet, setSheet] = useState(0); const [nonce, setNonce] = useState(0); const [downloading, setDownloading] = useState(false)
  useEffect(() => {
    let alive = true; let obj = ''
    setInfo(null); setError(''); setSrc(''); setPage(1); setZoom(1); setSheet(0)
    api.archivePreview(doc.id).then(async d => {
      if (!alive) return; setInfo(d)
      if (d.kind === 'image') {
        try { const bl = await apiBlob(api.archiveContentUrl(doc.id, true)); if (!alive) return; obj = URL.createObjectURL(bl); setSrc(obj) }
        catch (err) { if (alive) setError(errorText(err)) }
      }
    }).catch(err => { if (alive) setError(errorText(err)) })
    return () => { alive = false; if (obj) URL.revokeObjectURL(obj) }
  }, [doc.id, nonce])
  const pageKind = info && ['pdf', 'raster'].includes(info.kind)
  useEffect(() => {
    if (!pageKind) return undefined
    let alive = true; let obj = ''; setLoadingFile(true); setError(''); setSrc('')
    apiBlob(`/archive-documents/${encodeURIComponent(doc.id)}/pages/${page}`).then(bl => { if (!alive) return; obj = URL.createObjectURL(bl); setSrc(obj) }).catch(err => { if (alive) setError(errorText(err)) }).finally(() => { if (alive) setLoadingFile(false) })
    return () => { alive = false; if (obj) URL.revokeObjectURL(obj) }
  }, [doc.id, page, pageKind, nonce])
  async function download() {
    if (downloading) return
    setDownloading(true)
    try {
      const bl = await apiBlob(api.archiveContentUrl(doc.id)); const url = URL.createObjectURL(bl); const a = document.createElement('a'); a.href = url; a.download = doc.filename; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 2000); toast?.('已开始下载原件')
    } catch (err) { toast?.(errorText(err), 'error') } finally { setDownloading(false) }
  }
  const pageCount = info?.page_count || info?.pages || 0
  let body
  if (error) body = <div className="ap-state ap-error-state"><span className="ap-state-icon"><FileIcon size={26}/></span><strong>这份内容暂时无法展开</strong><p>{error}</p><div><button className="btn btn-ghost" onClick={() => { setError(''); setNonce(n => n + 1) }}><RefreshCw size={14}/>再试一次</button><button className="btn btn-primary" onClick={download}><Download size={14}/>下载原件查看</button></div></div>
  else if (!info) body = <Spinner label="正在展开这份私密馆藏…"/>
  else if (info.kind === 'image') body = loadingFile ? <Spinner label="正在载入原图…"/> : src ? <div className="ap-image-stage"><div className="ap-image-scroll"><img src={src} alt={doc.title} style={zoom === 1 ? undefined : { width: `${zoom * 100}%`, maxWidth: 'none' }}/></div><div className="ap-zoom-bar" aria-label="图片缩放"><button type="button" className="ap-icon-btn" aria-label="缩小图片" onClick={() => setZoom(z => Math.max(.5, +(z - .25).toFixed(2)))} disabled={zoom <= .5}><Minus size={15}/></button><span>{Math.round(zoom * 100)}%</span><button type="button" className="ap-icon-btn" aria-label="放大图片" onClick={() => setZoom(z => Math.min(3, +(z + .25).toFixed(2)))} disabled={zoom >= 3}><Plus size={15}/></button><button type="button" className="ap-link" onClick={() => setZoom(1)}>还原大小</button></div></div> : <Spinner label="正在载入原图…"/>
  else if (pageKind) body = <div className="ap-doc-stage">
    <div className="ap-doc-controls"><div className="ap-pager"><button type="button" className="ap-icon-btn" aria-label="上一页" disabled={page <= 1 || loadingFile} onClick={() => setPage(p => Math.max(1, p - 1))}><ChevronLeft size={17}/></button><span>第 <strong>{page}</strong> / {pageCount || '—'} 页</span><button type="button" className="ap-icon-btn" aria-label="下一页" disabled={page >= pageCount || loadingFile} onClick={() => setPage(p => Math.min(pageCount, p + 1))}><ChevronRight size={17}/></button></div><div className="ap-zoom-bar"><button type="button" className="ap-icon-btn" aria-label="缩小页面" onClick={() => setZoom(z => Math.max(.6, +(z - .15).toFixed(2)))}><Minus size={15}/></button><span>{Math.round(zoom * 100)}%</span><button type="button" className="ap-icon-btn" aria-label="放大页面" onClick={() => setZoom(z => Math.min(2.2, +(z + .15).toFixed(2)))}><Plus size={15}/></button></div></div>
    {loadingFile ? <Spinner label={`正在绘制第 ${page} 页…`}/> : src ? <div className="ap-canvas-scroll"><div className="ap-canvas" style={{ width: `${Math.round(zoom * 100)}%` }}><img src={src} alt={`${doc.title} 第 ${page} 页`} draggable="false"/></div></div> : <Spinner/>}
    <p className="ap-preview-foot"><ShieldCheck size={13}/>逐页图像预览 · 使用 {info.format || EXT_LABEL[extOf(doc.filename)]} 本地解析，原始内容不经外部服务</p>
  </div>
  else if (info.kind === 'docx') body = <div className="ap-doc-stage"><div className="ap-text-page ap-word-page" aria-label="文档文字预览">{(!info.blocks || !info.blocks.length) ? <div className="ap-no-text"><FileText size={24}/><p>这份文档中没有可提取的文字，可下载原件查看图文排版。</p></div> : info.blocks.map((b, i) => {
    if (b.type === 'heading') { const Level = `h${Math.min(6, Math.max(2, b.level || 2))}`; return <Level key={i}>{b.text}</Level> }
    if (b.type === 'list') return <div key={i} className="ap-word-list"><span>{b.ordered ? `${b.index || '·'}.` : '•'}</span><p>{b.text}</p></div>
    if (b.type === 'table') return <div key={i} className="ap-table-scroll"><table><tbody>{(b.rows || []).map((r, ri) => <tr key={ri}>{r.map((cell, ci) => <td key={ci}>{cell}</td>)}</tr>)}</tbody></table></div>
    return <p key={i} className={b.style === 'quote' ? 'ap-quote' : ''}>{b.text}</p>
  })}</div>{(info.truncated || info.blocks_truncated) && <p className="ap-truncated-note">文字摘录较长，此处展示节选。下载原件可查看完整内容。</p>}<p className="ap-preview-foot"><ShieldCheck size={13}/>以 {info.format || 'DOCX'} 提取的文字与表格预览 · 字体、分页与图片以原件为准</p></div>
  else if (info.kind === 'xlsx') { const s = info.sheets?.[sheet] || info.sheets?.[0]; body = <div className="ap-doc-stage"><div className="ap-sheet-tabs" role="tablist" aria-label="工作表">{info.sheets?.map((sh, i) => <button type="button" role="tab" aria-selected={i === sheet} key={i} className={i === sheet ? 'active' : ''} onClick={() => setSheet(i)}>{sh.name || `工作表 ${i + 1}`}</button>)}</div>{s ? (s.rows?.length ? <div className="ap-table-scroll ap-sheet-table"><table><tbody>{s.rows.map((r, ri) => <tr key={ri}>{r.map((cell, ci) => <td key={ci}>{cell ?? ''}</td>)}</tr>)}</tbody></table></div> : <div className="ap-no-text"><FileSpreadsheet size={25}/><p>此工作表中没有显示数据。</p></div>) : <div className="ap-no-text"><FileSpreadsheet size={25}/><p>未读取到显示的工作表，可下载原件查看。</p></div>}<p className="ap-preview-foot"><ShieldCheck size={13}/>表格内容预览 · 仅展示数据值，公式、样式与合并关系以原件为准</p></div> }
  else if (info.kind === 'text') body = <div className="ap-doc-stage"><div className="ap-text-page"><pre className="ap-text">{info.content || '这份文本中没有内容。'}</pre></div>{info.truncated && <p className="ap-truncated-note">文字内容较长，此处展示节选。下载原件可查看完整内容。</p>}<p className="ap-preview-foot"><ShieldCheck size={13}/>{info.format || '纯文本'} 安全预览 · 按纯文本显示，不执行其中的任何内容</p></div>
  else body = <div className="ap-state ap-unavailable"><span className="ap-state-icon"><FileIcon size={27}/></span><strong>这份资料暂不支持在线预览</strong><p>仍可完整保存在馆内，也可下载原件，用本机对应的应用打开。</p><button className="btn btn-primary" onClick={download}><Download size={14}/>下载原件</button><small>文件格式：{EXT_LABEL[extOf(doc.filename)] || extOf(doc.filename).toUpperCase()}</small></div>
  return <Modal title={doc.title} onClose={onClose} wide className="ap-modal ap-preview-modal">
    <div className="ap-preview">
      <div className="ap-preview-meta"><div className="ap-preview-tags"><span className={`ap-type-pill ${['pdf', 'raster', 'xlsx', 'docx', 'text', 'image'].includes(info?.kind) ? info.kind : 'file'}`}>{EXT_LABEL[extOf(doc.filename)] || extOf(doc.filename).toUpperCase()}</span><span>{catLabel(doc.category)}</span><span className="ap-dot">·</span><span>{fmtSize(doc.size)}</span><span className="ap-dot">·</span><time dateTime={doc.created_at}>封存于 {fmtDate(doc.created_at)}</time>{(doc.tags || []).map(t => <span className="ap-hash" key={t}>#{t}</span>)}</div><div className="ap-preview-actions"><span className="ap-original-name" title={doc.filename}>{doc.filename}</span><button type="button" className="btn btn-primary ap-download-btn" onClick={download} disabled={downloading}><Download size={15}/>{downloading ? '准备中…' : '下载原件'}</button></div></div>
      {doc.note && <p className="ap-preview-note"><span>备注</span>{doc.note}</p>}
      {body}
      <div className="ap-preview-bottom"><span><Lock size={13}/>私密域馆藏 · 不会进入云资料库、全局搜索或 AI 上下文</span><button type="button" className="btn btn-ghost" onClick={onClose}>收起</button></div>
    </div>
  </Modal>
}

export default function Archives() {
  const { toast } = useApp()
  const [kind, setKind] = useState('personal')
  const [vaults, setVaults] = useState([]); const [activeVaultId, setActiveVaultId] = useState('')
  const [docs, setDocs] = useState([]); const [totalDocs, setTotalDocs] = useState(0)
  const [loadingVaults, setLoadingVaults] = useState(true); const [loadingDocs, setLoadingDocs] = useState(false); const [loadError, setLoadError] = useState(''); const [docError, setDocError] = useState('')
  const [category, setCategory] = useState(''); const [queryInput, setQueryInput] = useState(''); const [query, setQuery] = useState('')
  const [createKind, setCreateKind] = useState(null); const [addOpen, setAddOpen] = useState(false); const [dropped, setDropped] = useState(null)
  const [preview, setPreview] = useState(null); const [editing, setEditing] = useState(null); const [pageDrag, setPageDrag] = useState(false)
  const docsRequest = useRef(0); const vaultsRequest = useRef(0)
  const kindVaults = useMemo(() => vaults.filter(v => v.kind === kind), [vaults, kind])
  const activeVault = useMemo(() => kindVaults.find(v => v.id === activeVaultId) || null, [kindVaults, activeVaultId])
  const stats = useMemo(() => vaults.reduce((a, v) => ({ count: a.count + (v.count || 0), bytes: a.bytes + (v.total_bytes || 0) }), { count: 0, bytes: 0 }), [vaults])
  const loadVaults = useCallback(async preferredId => {
    const rid = ++vaultsRequest.current; setLoadingVaults(true); setLoadError('')
    try {
      const res = await api.archiveVaults(); if (rid !== vaultsRequest.current) return
      const list = res.vaults || []; setVaults(list)
      setActiveVaultId(prev => list.some(v => v.id === preferredId) ? preferredId : list.some(v => v.id === prev) ? prev : (list.find(v => v.kind === kind)?.id || ''))
    } catch (err) { if (rid === vaultsRequest.current) { setLoadError(errorText(err)); if (err?.status === 401) window.dispatchEvent(new Event('startrail:unauthorized')) } }
    finally { if (rid === vaultsRequest.current) setLoadingVaults(false) }
  }, [kind])
  useEffect(() => { loadVaults() }, []) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    let alive = true
    if (!activeVaultId || !activeVault) { setDocs([]); setTotalDocs(0); setLoadingDocs(false); return undefined }
    const rid = ++docsRequest.current; setLoadingDocs(true); setDocError('')
    api.archiveDocuments({ vault_id: activeVaultId, category, q: query }).then(res => { if (alive && rid === docsRequest.current) { setDocs(res.documents ?? res.items ?? []); setTotalDocs(res.total || 0) } }).catch(err => { if (alive && rid === docsRequest.current) setDocError(errorText(err)) }).finally(() => { if (alive && rid === docsRequest.current) setLoadingDocs(false) })
    return () => { alive = false }
  }, [activeVaultId, activeVault, category, query])
  function selectKind(k) { if (k === kind) return; setKind(k); setCategory(''); setQuery(''); setQueryInput(''); setDocs([]); setTotalDocs(0); const first = vaults.find(v => v.kind === k); setActiveVaultId(first?.id || '') }
  function search(e) { e?.preventDefault(); setQuery(queryInput.trim()) }
  async function refreshDocs() { if (!activeVaultId) return; setDocError(''); try { const res = await api.archiveDocuments({ vault_id: activeVaultId, category, q: query }); setDocs(res.documents ?? res.items ?? []); setTotalDocs(res.total || 0) } catch (err) { setDocError(errorText(err)) } }
  function clearSearch() { setQueryInput(''); setQuery('') }
  function onPreviewChanged() { setEditing(null); setPreview(null); refreshDocs(); loadVaults(activeVaultId) }
  function closePreview() {
    setPreview(null)
  }
  function openVaultCreate(k) { setCreateKind(k) }
  function onDropFiles(fileList) { setDropped(fileList); setAddOpen(true) }
  if (loadingVaults && !vaults.length) return <div className="archive-page"><div className="ap-shell"><Spinner label="正在推开档案馆的门…"/></div></div>
  const emptyKind = !loadingVaults && !loadError && !kindVaults.length
  return <div className="archive-page" onDragEnter={e => { if (e.dataTransfer?.types?.includes('Files') && activeVault && !addOpen) setPageDrag(true) }} onDragOver={e => { if (e.dataTransfer?.types?.includes('Files') && activeVault && !addOpen) e.preventDefault() }} onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget)) setPageDrag(false) }} onDrop={e => { if (activeVault && !addOpen && e.dataTransfer?.files?.length) { e.preventDefault(); setPageDrag(false); onDropFiles(e.dataTransfer.files) } }}>
    {pageDrag && activeVault && <div className="ap-page-drop" aria-hidden="true"><div><span><ArrowDownToLine size={27}/></span><strong>松开以存入「{activeVault.name}」</strong><small>把珍贵的底稿交给这座私密档案馆</small></div></div>}
    <div className="ap-shell">
      <header className="ap-hero">
        <div className="ap-hero-glow" aria-hidden="true"/>
        <div className="ap-hero-copy"><div className="ap-eyebrow"><span/><Lock size={12}/>PRIVATE ARCHIVE <i>·</i> 私密域</div><h1>私密档案馆<span>。</span></h1><p>有些珍贵，不必公开。<br/>把学习与成长的原件妥帖封存，等未来的你轻轻翻开。</p><div className="ap-hero-meta"><span><ShieldCheck size={14}/>本机私有存储</span><span><Lock size={13}/>仅当前登录账号可见</span></div></div>
        <HeroArt />
      </header>
      {loadError && <div className="ap-error-banner" role="alert"><div><strong>档案馆暂时没有回应</strong><span>{loadError}</span></div><button className="btn btn-ghost" onClick={() => loadVaults(activeVaultId)}><RefreshCw size={14}/>重新连接</button></div>}
      {!loadError && <>
        <div className="ap-kind-nav" role="tablist" aria-label="档案馆类型">{Object.entries(KINDS).map(([id, meta]) => { const own = vaults.filter(v => v.kind === id); const count = own.reduce((s, v) => s + (v.count || 0), 0); return <button type="button" key={id} role="tab" aria-selected={kind === id} className={`ap-kind-tab ${id} ${kind === id ? 'active' : ''}`} onClick={() => selectKind(id)}><span className="ap-kind-icon">{id === 'personal' ? <LockKeyhole size={19}/> : <Archive size={19}/>}</span><span><strong>{meta.label}<small>{meta.en}</small></strong><em>{own.length ? `${own.length} 座分馆 · ${count} 份馆藏` : '等待开启新的篇章'}</em></span><i>{kind === id ? `${count}` : ''}</i></button> })}
          <div className="ap-domain-sign"><div><ShieldCheck size={18}/><span><strong>独立私密域</strong><small>云库与 AI 不可读取</small></span></div><p>馆藏存放在独立的保险柜里，<br/>只在这里被封存、展开与翻阅。</p><span className="ap-domain-line"/></div>
        </div>
        {emptyKind ? <section className="ap-empty-vault"><VaultArt kind={kind} wide/><div className="ap-empty-copy"><span className="ap-small-caps">{kind === 'class' ? 'YOUR CLASS, YOUR STORY' : 'A QUIET PLACE FOR YOUR STORY'}</span><h2>{kind === 'class' ? '为班级，建一座时光档案馆' : '为重要的经历，建一座专属档案馆'}</h2><p>{kind === 'class' ? '每一个集体都有值得珍藏的片刻。建一座班级馆，把通知、影像与共同的回忆留在属于大家记忆的地方。' : '把课程笔记、成长记录与重要原件整理成册，让每一次回望都有迹可循。'}</p><button type="button" className="btn btn-primary ap-lg-btn" onClick={() => openVaultCreate(kind)}><Plus size={17}/>{kind === 'class' ? '建立第一座班级馆' : '建立新的个人馆'}<Sparkles size={15}/></button></div></section> : <>
          <div className="ap-vault-strip" aria-label="选择分馆">{kindVaults.map(v => <button type="button" key={v.id} className={`ap-vault-tab ${v.id === activeVaultId ? 'active' : ''}`} aria-pressed={v.id === activeVaultId} onClick={() => setActiveVaultId(v.id)}><span className={`ap-vault-ornament ${v.kind}`}><FolderLock size={19}/></span><span><strong>{v.name}</strong><small>{v.count ? `${v.count} 份馆藏 · ${fmtSize(v.total_bytes || 0)}` : '一座新馆 · 尚待封存'}</small></span>{v.id === activeVaultId && <Sparkles size={14}/>}</button>)}<button type="button" className="ap-vault-add" onClick={() => openVaultCreate(kind)}><Plus size={16}/>新建{KINDS[kind].short}</button></div>
          {activeVault && <section className="ap-collection">
            <div className="ap-collection-head"><div><div className="ap-collection-kicker"><span>{activeVault.kind === 'class' ? 'CLASS COLLECTION' : 'PERSONAL COLLECTION'}</span><i/></div><h2>{activeVault.name}</h2><p>{activeVault.description || (activeVault.kind === 'class' ? '在这里，收存你们共同经历过的每一个重要时刻。' : '在这里，收存你的每一次积累与成长。')}</p></div><button type="button" className="btn btn-primary ap-upload-btn" onClick={() => { setDropped(null); setAddOpen(true) }}><Upload size={16}/>存入资料</button></div>
            <div className="ap-toolbar"><form className="ap-search" onSubmit={search} role="search"><Search size={16}/><input type="search" value={queryInput} onChange={e => setQueryInput(e.target.value)} placeholder="搜索馆藏标题、备注或标签…" aria-label="搜索本馆馆藏" maxLength={80}/>{queryInput && <button type="button" aria-label="清除搜索词" onClick={clearSearch}><X size={15}/></button>}<button type="submit" className="ap-search-go">搜索</button></form><div className="ap-filters" role="group" aria-label="按分类筛选"><button type="button" className={!category ? 'active' : ''} aria-pressed={!category} onClick={() => setCategory('')}>全部</button>{CATEGORIES.map(c => <button type="button" key={c.id} className={category === c.id ? 'active' : ''} aria-pressed={category === c.id} onClick={() => setCategory(c.id)}>{c.label}</button>)}</div></div>
            <div className="ap-result-bar"><span>{loadingDocs ? '正在整理馆藏…' : query || category ? `找到 ${totalDocs} 份相符馆藏` : `本馆共收存 ${totalDocs} 份${totalDocs ? '资料' : '资料'}`}</span>{(query || category) && <button type="button" className="ap-link" onClick={() => { clearSearch(); setCategory('') }}>查看全部馆藏</button>}<small><Lock size={12}/>仅显示当前档案馆内的内容</small></div>
            {docError ? <div className="ap-error-box ap-doc-error" role="alert"><strong>未能读取馆藏列表</strong><span>{docError}</span><button className="btn btn-ghost" onClick={refreshDocs}><RefreshCw size={14}/>重试</button></div> : loadingDocs && !docs.length ? <Spinner label="正在翻找馆藏…"/> : docs.length ? <div className="ap-doc-grid">{docs.map((doc, i) => <article key={doc.id} data-doc-id={doc.id} className={`ap-doc-card ext-${extOf(doc.filename)}`} style={{ '--i': Math.min(i, 8) }}>
              <button type="button" className="ap-doc-open" onClick={() => setPreview(doc)} aria-label={`预览 ${doc.title}`}><div className="ap-doc-top"><DocGlyph ext={doc.filename}/><span className="ap-doc-cat">{catLabel(doc.category)}</span></div><div className="ap-doc-title"><h3>{doc.title}</h3><p title={doc.filename}>{doc.filename}</p></div>{doc.note ? <p className="ap-doc-note">{doc.note}</p> : <p className="ap-doc-filename-tail">{EXT_LABEL[extOf(doc.filename)] || '原始资料'} · {fmtSize(doc.size)}</p>}<div className="ap-doc-tags">{doc.tags?.slice(0, 3).map(t => <span key={t}>#{t}</span>)}{doc.tags?.length > 3 && <span>+{doc.tags.length - 3}</span>}</div></button>
              <footer className="ap-doc-foot"><time dateTime={doc.created_at}>{fmtDate(doc.created_at)}</time><span><ShieldCheck size={13}/>已封存</span><button type="button" className="ap-icon-btn ap-doc-more" aria-label={`整理或删除 ${doc.title}`} onClick={() => setEditing(doc)}><svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="1.5"/><circle cx="12" cy="12" r="1.5"/><circle cx="19" cy="12" r="1.5"/></svg></button></footer>
            </article>)}</div> : <div className="ap-empty-collection"><EmptyCollectionArt/><div><h3>{query || category ? '没有找到相符的馆藏' : '这座馆，正等待第一份珍藏'}</h3><p>{query || category ? '可以换一个关键词，或放宽分类筛选。有些记忆，只需换一种方式寻找。' : '把一份笔记、一张照片或一页奖状放进来，让它在这里拥有一个被认真保管的位置。'}</p>{query || category ? <button className="btn btn-ghost" onClick={() => { clearSearch(); setCategory('') }}>清除筛选条件</button> : <button type="button" className="btn btn-primary" onClick={() => { setDropped(null); setAddOpen(true) }}><ArrowDownToLine size={16}/>存入第一份资料</button>}</div></div>}
          </section>}
        </>}
        {vaults.length > 0 && <footer className="ap-footprint"><div className="ap-footprint-orbit" aria-hidden="true"><span/><span/><span/></div><div><span className="ap-small-caps">KEPT SAFELY, FOR YOUR STORY</span><p>个人馆与班级馆共收存 <strong>{stats.count}</strong> 份馆藏 · 占用本机私密空间 <strong>{fmtSize(stats.bytes)}</strong></p></div><span className="ap-footprint-rule"/><small><Lock size={12}/>私密域独立于云资料库 · 不参与全局检索、AI 总结与 MCP 调用</small></footer>}
      </>}
    </div>
    {createKind && <CreateVaultModal kind={createKind} onClose={() => setCreateKind(null)} onCreated={async v => { setCreateKind(null); await loadVaults(v.id); toast?.(`「${v.name}」已建立，正在等你存入第一份珍藏。`) }} />}
    {addOpen && activeVault && <AddDocumentModal vault={activeVault} dropped={dropped} onClose={() => { setAddOpen(false); setDropped(null) }} onFinished={count => { setAddOpen(false); setDropped(null); toast?.(`已妥帖存入 ${count} 份资料。`); refreshDocs(); loadVaults(activeVaultId) }} />}
    {preview && <ArchivePreview doc={preview} onClose={closePreview} toast={toast}/>}
    {editing && <EditDocumentModal doc={editing} onClose={() => setEditing(null)} onChanged={onPreviewChanged} onDeleted={id => { setEditing(null); setPreview(p => p?.id === id ? null : p); toast?.('这份馆藏已永久删除。'); refreshDocs(); loadVaults(activeVaultId) }}/>}
  </div>
}
