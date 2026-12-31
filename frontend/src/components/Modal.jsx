import { useEffect, useRef } from 'react'
import { createPortal } from 'react-dom'

export default function Modal({ title, onClose, children, wide = false, className = '' }) {
  const dialog = useRef(null)
  const close = useRef(onClose)
  close.current = onClose
  useEffect(() => {
    const origin = document.activeElement
    const el = dialog.current
    const first = el.querySelector('input,textarea,select') || el.querySelector('button')
    first?.focus()
    const onKey = (e) => {
      if (e.key === 'Escape') close.current?.()
      if (e.key !== 'Tab') return
      const list = [...el.querySelectorAll('button,input,textarea,select,a[href]')].filter(n => !n.disabled && n.getClientRects().length)
      if (document.activeElement === (e.shiftKey ? list[0] : list.at(-1))) {
        e.preventDefault(); (e.shiftKey ? list.at(-1) : list[0])?.focus()
      }
    }
    window.addEventListener('keydown', onKey)
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { window.removeEventListener('keydown', onKey); document.body.style.overflow = prev; origin?.focus() }
  }, [])
  return createPortal(
    <div className="modal-back" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose?.() }}>
      <div ref={dialog} className={'modal' + (wide ? ' wide' : '') + (className ? ' ' + className : '')} role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-head">
          <h3>{title}</h3>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose} aria-label="关闭">✕</button>
        </div>
        {children}
      </div>
    </div>, document.getElementById('dialog-root') ?? document.body
  )
}
