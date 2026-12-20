from pathlib import Path as P
import sys,subprocess
sys.path.insert(0,str(P(__file__).resolve().parent))
import install,compact
o=P(sys.argv[1])  # 未変更の公式拡張のフォルダー
raw=(o/'out/extension.js').read_bytes()
latest='26.1212.42035' in o.name
newest='26.1215.40051' in o.name
def test(new):
 h=(install.queue_host(raw) if new else raw).decode()
 if newest:
  start=h.index("class extends Se{constructor(r){super();this.options=r;this.submission=iot")
  code=h[start:h.index(';function OTr(',start)]
 elif latest:
  start=h.index("class extends ve{constructor(r){super();this.options=r;this.submission=Tnt")
  code=h[start:h.index(';function vwr(',start)]
 else:code=h[h.index('class extends me{constructor(r){super();this.options=r;this.submission=_Xe'):h.index(';function zfr(')]
 # Expose the actual bundled queue insertion method in this isolated fixture only.
 code=code[:-1]+' slot(...args){return this.#'+('o' if newest else 'i')+'(...args)}}'
 u=next((o/'webview/assets/async').glob('752753.*.js' if newest else '933384.*.js' if latest else '405566.*.js'))
 s=(compact.render("assets/async/"+u.name,u.read_bytes()) if new else u.read_bytes()).decode()
 callback='async'+s.split('handleEditedMessageSubmitted:async',1)[1].split(',handleSendNowMessage:',1)[0]
 entry=''
 if newest and new:entry=s[s.index('if(C!=null){if(e.get(mu)?.position!==C'):s.index('let el={stack:[],error:void 0,hasError:!1};try{let o,ep,eh,eg,ef,ev=')]
 elif latest and new:entry=s[s.index('if(I!=null){if(e.get(mC)?.position!==I'):s.index('let es={stack:[],error:void 0,hasError:!1};try{let o,ed,ec,eu,em,ep=')]
 elif new:entry=s[s.index('if(I!=null){if(e.get(ma)?.position!==I'):s.index('let el={stack:[],error:void 0,hasError:!1};try{let o,ec,eu,em,ep,eh=')]
 testcode=r"""
const assert=require('node:assert/strict'),me=class{},_Xe=()=>({}),Yc=[],go={default:require('node:util').isDeepStrictEqual},uO=()=>false,Ya=class{},ci=class{},wr=class{},mr=class{};
const aN=uO,yd=Yc,ve=me,Tnt=_Xe,bo=go,cl=ci,gi=wr,Ir=Ya,Fr=mr;
const yN=uO,ac=Yc,Se=me,iot=_Xe,Lo=go,dl=ci,Ci=wr,Mr=Ya,Yr=mr;
const jobs=new Map(),setTimeout=(fn,ms)=>{jobs.set(fn,ms);return fn},clearTimeout=fn=>jobs.delete(fn);
async function flush(){for(let i=0;i<5;i++)await new Promise(r=>setImmediate(r))}
async function pass(){const j=[...jobs.keys()];for(const f of j)if(jobs.delete(f))f();await flush()}
const Manager=CODEHERE;
const newer=NEWFLAG;
const row={id:'old',context:{},text:'same'},edit={id:'new',context:{},text:'changed'};
async function fixture(){
 let ready=false,lock=true,other=false,writing=false,events,tries=0,sent=[],warnings=[],audits=[],state={t:[row]};
 let m=new Manager({storage:{read:()=>({value:state}),load:async()=>state,update:async fn=>{state=fn(state)}},logger:{warning:s=>warnings.push(s),error:s=>warnings.push(s)},tabsAudit:e=>audits.push(e),loadMessageHistory:async()=>{},findUnacceptedMessageIds:(t,ids)=>new Set(ids),hasLocalHistorySubscription:()=>true,canSend:()=>ready,
 execution:()=>({subscribe:e=>{events=e;return ()=>{}},isClientReady:()=>true,tryAcquireStartTurn:()=>!other,releaseStartTurn(){},acquireSendLock:async()=>lock?{release(){}}:null,errorReason:e=>e.message,prepare:async(t,msg)=>{tries++;if(writing)throw Error('thread t already has an active writer');return {submission:{conversationId:t,steer:{restoreMessage:{context:{}}}}}}})});
 m.submission.submitPrepared=async()=>{sent.push('once');return {status:'sent',turnId:'x'}};
 await flush();
 return {m,sent,warnings,audits,tries:()=>tries,complete(){events.turnCompleted({conversationId:'t',status:'completed'})},set(o){if('ready'in o)ready=o.ready;if('lock'in o)lock=o.lock;if('other'in o)other=o.other;if('writing'in o)writing=o.writing},state:()=>state,replace:r=>state.t=[r]};
}
(async()=>{
 let f=await fixture();let pos={messageId:'old',nextMessageId:'tail'};
 let result=f.m.slot([row,{...row,id:'tail'}],edit,pos);
 assert.deepEqual(result.map(x=>x.id),newer?['new','tail']:['old','new','tail']);
 if(newer)assert.throws(()=>f.m.slot([{...row,submission:{status:'sending'}}],edit,pos));
 f.complete();await flush();f.set({ready:true});await pass();assert.equal(f.sent.length,newer?1:0);
 console.log(newer?'fixed':'baseline','edit rows',result.length,'late-ready sent',f.sent.length);f.m.dispose();
 let cleared=0,cur,w=null,x=null,ma={},e={get:()=>cur,resolve:()=>({set:value=>cur=value})},nW={cu:()=>cleared++};
 const mC=ma,mu=ma,oi={c:()=>cleared++},nZ=oi;const commit=CALLBACK;
 cur={position:pos,retainSubmittedFiles(){},clearAndRestoreDraft(cb){cb()}};
 await commit({},()=>{},pos);assert.equal(cleared,newer?1:0);
 console.log('edit finished after stale render',cleared);
 if(!newer)return;
 let tabsSavingEdits=new WeakSet(),count=0;cur={position:pos};
 async function save(EDITPOS){ENTRY try{await flush();count++}finally{tabsSavingEdits.delete(EDITPOS)}}
 await Promise.all([save(pos),save(pos),save({...pos})]);assert.equal(count,1);
 for(const key of ['lock','other','writing']){
  let f=await fixture();f.set({ready:true,[key]:key!=='lock'});f.complete();await flush();assert.equal(f.sent.length,0);
  f.set({[key]:key==='lock'});await pass();await pass();assert.equal(f.sent.length,1,JSON.stringify(f.warnings));f.m.dispose();
 }
 for(const extra of [{pausedReason:'interrupted'},{id:'different'},{submission:{status:'outcome-unknown'}},{submission:{status:'sending'}}]){
  let f=await fixture();f.complete();await flush();f.set({ready:true});f.replace({...row,...extra});await pass();assert.equal(f.sent.length,0);f.m.dispose();
 }
 f=await fixture();f.set({ready:true,writing:true});f.complete();await flush();for(let i=0;i<9;i++)await pass();
 assert.equal(f.sent.length,0);assert.equal(f.tries(),6);assert.equal(jobs.size,0);assert.match(f.state().t[0].pausedReason,/active writer/);
 assert(f.audits.some(a=>a.event==='defer'&&a.reason==='active-writer'),'active-writer audit logged');
 assert(f.audits.some(a=>a.event==='recheck-exhausted'),'recheck-exhausted audit logged');
 f.m.dispose();
 // v1.8.0: pending status and late canSend are rechecked and logged.
 f=await fixture();
 assert(f.audits.some(a=>a.event==='defer'&&a.reason==='canSend-false'),'canSend-false audit logged');
 f.replace({...row,id:'pending-1',submission:{hostId:void 0,status:'pending'}});
 assert.equal(f.m.tabsRecheck('t',f.state().t[0],'pending-check'),true);
 assert(f.audits.some(a=>a.event==='recheck'&&a.reason==='pending-check'));
 f.m.dispose();
 f=await fixture();f.complete();f.m.dispose();await pass();assert.equal(f.sent.length,0);assert.equal(jobs.size,0);
 console.log('PASS double save, lock, start race, writer, pause, replacement, unknown, sending, bounded retry, disposal, audit, pending');
})().catch(e=>{console.error(e);process.exitCode=1});
""".replace('EDITPOS','C' if newest else 'I').replace('CODEHERE',code).replace('NEWFLAG','true' if new else 'false').replace('CALLBACK',callback).replace('ENTRY',entry)
 r=subprocess.run(['node'],input=testcode.encode(),capture_output=True)
 print(r.stdout.decode(),r.stderr.decode()[-850:]);assert not r.returncode
test(False)
test(True)
