import {useState,useEffect} from 'react'
import {api} from '../api'
import {useApp,errText} from '../ctx'

const options = {stats:'日程数、完成数、时长、缺考与遗漏数',grade_changes:'得分率变化',people_count:'同行人数',material_count:'资料数量'}
export function FieldChoice({value,change}) {
  return <fieldset className="ai-fields"><legend>允许发送的统计</legend>
    {Object.entries(options).map(([id,label])=><label key={id}><input type="checkbox" checked={value.includes(id)} onChange={e=>change(e.target.checked?[...value,id]:value.filter(x=>x!==id))}/> {label}</label>)}
    <p className="small muted">不发送标题、备注、手写内容、联系人信息或文件原件。</p>
  </fieldset>
}

export default function ReviewAI({id,stale}) {
  const [fields,setFields]=useState(['stats','grade_changes'])
  const [draft,setDraft]=useState(null)
  const [reply,setReply]=useState(null)
  const [busy,setBusy]=useState(false)
  const {toast}=useApp()
  useEffect(()=>{api.listAiPreviews(id).then(r=>setReply(r.items.find(x=>x.status==='sent'))).catch(e=>toast(errText(e),'err'))},[id])
  const act=async action=>{
    setBusy(true)
    try {
      const data=await (action==='preview'?api.createAiPreview(id,fields):action==='cancel'?api.cancelAiPreview(draft.id):api.confirmAiPreview(draft.id))
      setDraft(data.status==='pending'?data:null)
      if(data.status==='sent')setReply(data)
      if(data.error)toast(data.error,'err')
    }catch(e){toast(errText(e),'err')}finally{setBusy(false)}
  }
  return <section className="ai-summary">
    <h3>AI 解读</h3>
    {reply && <div className="quote"><small>上次生成 · {reply.updated_at} · 供参考</small><p>{reply.result_text}</p></div>}
    {!draft ? <><FieldChoice value={fields} change={setFields}/><div className="row">
      <button type="button" className="btn btn-sm" disabled={busy||!fields.length||stale} onClick={()=>act('preview')}>预览 AI 请求</button><a href="#/ai">配置 AI</a>
    </div></> : <>
      <p>{draft.endpoint} · {draft.model}</p>
      {draft.privacy.leak_scan.status!=='passed'&&<p role="alert">隐私检查未通过，已阻止发送。请取消后重新选择字段。</p>}
      <pre className="quote small">{JSON.stringify(draft.request_body,null,2)}</pre>
      <div className="row"><button className="btn btn-sm btn-primary" disabled={busy||stale||draft.privacy.leak_scan.status!=='passed'} onClick={()=>act('send')}>{busy?'处理中…':'确认发送这一份'}</button><button className="btn btn-sm" disabled={busy} onClick={()=>act('cancel')}>取消</button></div>
    </>}
  </section>
}
