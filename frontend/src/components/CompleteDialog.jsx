import { useState } from 'react'
import Modal from './Modal'
import { api } from '../api'
import { useApp, errText } from '../ctx'

export default function CompleteDialog({ event, onClose, onDone }) {
  const { toast } = useApp()
  const [minutes, setMinutes] = useState(event.planned_minutes ?? 30)
  const [note, setNote] = useState(event.note || '')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await api.completeEvent(event.id, { actual_minutes: Number(minutes), note })
      toast(`已完成「${event.title}」，记录 ${minutes} 分钟`, 'complete')
      onDone?.()
      onClose?.()
    } catch (err) { toast(errText(err), 'err') }
    finally { setBusy(false) }
  }

  return (
    <Modal title="完成并记录实际时长" onClose={onClose}>
      <form onSubmit={submit}>
        <p className="muted small">「{event.title}」 · 计划 {event.planned_minutes ?? '—'} 分钟</p>
        <label className="field mt12">
          <span>实际用了多少分钟？</span>
          <input className="input" type="number" min="0" max="1440" required value={minutes}
                 onChange={(e) => setMinutes(e.target.value)} autoFocus />
        </label>
        <div className="row mt8">
          {[15, 25, 30, 45, 60, 90].map((n) => (
            <button type="button" key={n} className="btn btn-sm" onClick={() => setMinutes(n)}>{n} 分</button>
          ))}
        </div>
        <label className="field mt12">
          <span>备注（可选）</span>
          <textarea className="textarea" style={{ minHeight: 60 }} value={note} onChange={(e) => setNote(e.target.value)} placeholder="今天学得怎么样？" />
        </label>
        <div className="modal-foot">
          <button type="button" className="btn" onClick={onClose}>取消</button>
          <button className="btn btn-primary" disabled={busy}>{busy ? '保存中…' : '完成并记录'}</button>
        </div>
      </form>
    </Modal>
  )
}
