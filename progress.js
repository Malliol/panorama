const progressKey='panorama.reading.v1'
let progressTimer,storageWarned=false
function readState(){
 try{return JSON.parse(localStorage.getItem(progressKey))||{entries:{}}}
 catch{return {entries:{}}}
}
let readingState=readState()
function saveReading(){
 clearTimeout(progressTimer)
 try{
  localStorage.setItem(progressKey,JSON.stringify(readingState))
 }catch{
  if(!storageWarned){storageWarned=true;toast('Не удалось сохранить позицию. Проверьте свободное место в браузере.')}
 }
}
function rememberView(){
 const articleVisible=mode!==3&&detail.clientHeight>0&&posts[current]
 readingState.view={url:articleVisible?posts[current][9]:null,mode,src,cat,day,folded:document.body.classList.contains('folded'),focus:document.body.classList.contains('focusRead')&&!!articleVisible,reading:document.body.classList.contains('reading'),feedTop:feed.scrollTop}
}
function recordPosition(){
 const box=document.querySelector('#bodyText')
 if(!box?.dataset.ready||!detail.clientHeight||mode===3||!posts[current]||box.dataset.ready!==posts[current][9])return
 const url=box.dataset.ready,limit=detail.scrollHeight-detail.clientHeight
 const y=detail.getBoundingClientRect().top
 const ps=box.children
 let left=0,right=ps.length
 while(left<right){
  const mid=(left+right)>>1
  if(ps[mid].getBoundingClientRect().bottom<=y)left=mid+1
  else right=mid
 }
 const rect=ps[left]?.getBoundingClientRect()
 const ratio=limit>0?Math.min(1,Math.max(0,detail.scrollTop/limit)):0
 const entry={ratio,percent:ratio===1?100:Math.floor(100*ratio),index:left,offset:rect?(y-rect.top)/Math.max(1,rect.height):null,at:Date.now()}
 readingState.entries[url]=entry
 historyIds.add(current)
 const count=document.getElementById('count-2')
 if(count)count.textContent=historyIds.size
 const chip=document.getElementById('read-'+current)
 if(chip)chip.textContent=progressLabel(current)
 rememberView()
 clearTimeout(progressTimer);progressTimer=setTimeout(saveReading,180)
}
function progressLabel(i){
 const entry=readingState.entries[posts[i][9]]
 return !entry?'':entry.percent===100?'✓ Прочитано':entry.percent?entry.percent+'% прочитано':'Открыто'
}
function restorePosition(box,p){
 if(!box.isConnected||!detail.clientHeight)return
 const old=readingState.entries[p[9]]
 const rect=old&&box.children[old.index]?.getBoundingClientRect()
 let target=(old?.ratio||0)*(detail.scrollHeight-detail.clientHeight)
 if(rect&&old.ratio>0&&old.ratio<1&&old.offset!==null&&old.offset>=0)
  target=detail.scrollTop+rect.top-detail.getBoundingClientRect().top+old.offset*rect.height
 detail.scrollTop=Math.max(0,target)
 box.dataset.ready=p[9]
 if(!old||historyIds.has(current)===false)recordPosition()
 rememberView();saveReading()
}
function restoreReading(){
 posts.forEach((p,i)=>{if(readingState.entries[p[9]])historyIds.add(i)})
 const last=readingState.view
 if(last){
  current=posts.findIndex(p=>p[9]===last.url)
  mode=last.mode||0;src=sources().includes(last.src)?last.src:'';cat=topics().includes(last.cat)?last.cat:''
  day=/^\d{4}-\d{2}-\d{2}$/.test(last.day)?last.day:''
  if(last.folded)toggleSide()
  if(last.focus&&current>=0)document.body.classList.add('focusRead')
  if(last.reading&&(current>=0||mode===3))document.body.classList.add('reading')
 }
 draw()
 if(last)feed.scrollTop=last.feedTop||0
 refresh()
}
detail.addEventListener('scroll',recordPosition,{passive:true})
function flushView(){rememberView();saveReading()}
window.addEventListener('pagehide',flushView)
document.addEventListener('visibilitychange',()=>{if(document.hidden)flushView()})
