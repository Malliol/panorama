const endpoint=['localhost','127.0.0.1'].includes(location.hostname)?'/fetch':'https://panorama-reader.nik-mirosh.workers.dev/'
const osu='http://www.osu.ru/doc/135/type/2'
const defaults=[osu,'https://habr.com/ru/rss/articles/','https://ria.ru/export/rss2/archive/index.xml']
const clean=s=>(s||'').replace(/\s+/g,' ').trim()
const txt=(d,s)=>clean(d.querySelector(s)?.textContent)
const html=s=>new DOMParser().parseFromString(s,'text/html')
function link(href,base){
 try{
 if(!href||href.startsWith('#'))return ''
 let u=new URL(href,base)
 if(!/^https?:$/.test(u.protocol)||u.username||u.password||u.port)return ''
 u.hash='';for(let k of [...u.searchParams.keys()])if(/^(utm_|fbclid|gclid)/i.test(k))u.searchParams.delete(k)
 return u.href
 }catch{return ''}
}
async function load(url){
 try{return await loadOnce(url)}
 catch(e){
  if(/HTTP 4|Недопустимый/.test(e.message))throw e
  await new Promise(resolve=>setTimeout(resolve,900))
  return loadOnce(url)
 }
}
async function loadOnce(url){
 const r=await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url}),signal:AbortSignal.timeout(21000)})
 if(!r.ok){const msg=await r.text();throw Error(msg.length<120?msg:'Источник недоступен. HTTP '+r.status)}
 let bytes=await r.arrayBuffer(),cs=r.headers.get('X-Encoding')||new TextDecoder().decode(bytes.slice(0,2000)).match(/(?:charset|encoding)=["']?([\w-]+)/i)?.[1]||'utf-8'
 return [new TextDecoder(cs).decode(bytes),r.headers.get('X-Page')||url]
}
function parseDate(s){
 const m=s?.match(/^(\d\d)\.(\d\d)\.(\d{2,4})/)
 if(m)s=(m[3].length===2?'20':'')+m[3]+'-'+m[2]+'-'+m[1]+'T00:00:00'
 return Date.parse(s)||0
}
async function discover(url,follow=true){
 const [raw,base]=await load(url),host=new URL(base).hostname.replace(/^www\./,'')
 let label=({'osu.ru':'ОГУ','habr.com':'Хабр','ria.ru':'РИА Новости'})[host]||host
 let rows=new Map(),next='',kind='HTML'
 function add(h,t,date,category,author,summary,cover){
   let target=link(h,base)
   if(!target||!clean(t)||rows.has(target))return
   rows.set(target,{cover:imageUrl(cover,target),url:target,title:clean(t).slice(0,350),time:parseDate(date),category:clean(category).slice(0,48)||'Новости',author:clean(author).slice(0,120),summary:clean(summary).slice(0,800)})
 }
 if(/<(rss|feed|rdf:RDF)\b/i.test(raw.slice(0,1800))){
  kind='RSS / Atom'
  const xml=new DOMParser().parseFromString(raw,'application/xml')
  for(let e of xml.querySelectorAll('item,entry')){
    let a=e.querySelector('link[rel="alternate"],link:not([rel])')
    let desc=html(txt(e,'description,summary,content'))
    let cover=e.querySelector('enclosure[type^="image"],link[type^="image"]')||e.getElementsByTagNameNS('*','thumbnail')[0]
    add(a?.getAttribute('href')||a?.textContent?.trim(),txt(e,'title'),txt(e,'pubDate,published,updated'),txt(e,'category')||e.querySelector('category')?.getAttribute('term'),txt(e,'author')||e.getElementsByTagNameNS('*','creator')[0]?.textContent,desc.body.textContent,cover?.getAttribute('url')||cover?.getAttribute('href')||imageSrc(desc.querySelector('img')))
  }
 }else{
  const d=html(raw)
  if(host==='osu.ru'&&d.querySelector('.newsblock h3.news a[news_id]')){
   kind='ОГУ · HTML'
   for(let b of d.querySelectorAll('.newsblock')){
    let a=b.querySelector('h3.news a[news_id]')
    if(a)add(a.getAttribute('href'),a.textContent,txt(b,'.newsdate'),'Университет',a.title,'',imageSrc(b.querySelector('img')))
   }
   let month=base.match(/month\/(\d+)\/year\/(\d+)/)
   let dt=month?new Date(+month[2],+month[1]-1,1):new Date([...rows.values()][0].time||Date.now())
   dt.setDate(1);dt.setMonth(dt.getMonth()-1)
   next=osu+'/month/'+String(dt.getMonth()+1).padStart(2,'0')+'/year/'+dt.getFullYear()
  }else{
   const alt=link(d.querySelector('link[rel~=alternate][type*="rss"],link[rel~=alternate][type*="atom"]')?.getAttribute('href'),base)
   if(alt&&follow)try{return await discover(alt,false)}catch{}
   next=link(d.querySelector('[rel=next],a.next,.pagination-next a')?.getAttribute('href'),base)
   if(!next)next=link([...d.links].find(a=>/^(следующая|далее|next|older posts|предыдущие записи|›|→)$/i.test(clean(a.textContent)))?.getAttribute('href'),base)
   if(next&&new URL(next).hostname!==new URL(base).hostname)next=''
   d.querySelectorAll('nav,footer,aside,script,style,form,body>header,[role=navigation]').forEach(x=>x.remove())
   if(d.querySelector('meta[property="og:type"][content="article"]')||d.querySelectorAll('article').length===1&&d.querySelector('article h1')&&d.querySelectorAll('article p').length>2){
    add(base,txt(d,'h1')||d.title,d.querySelector('time')?.dateTime,'','','',d.querySelector('meta[property="og:image"]')?.content)
   }else{
    let groups=new Map()
    for(let a of d.querySelectorAll('a[href]')){
     let t=clean(a.querySelector('h2,h3,h4')?.textContent||a.textContent),h=link(a.getAttribute('href'),base)
     if(!h||h===base||t.length<8||t.length>330||new URL(h).hostname!==new URL(base).hostname||/\.(png|jpe?g|pdf|zip|docx?)($|\?)/i.test(h))continue
     let b=a.closest('article,li,tr,.post,.news-item,.card')||a.parentElement.parentElement
     let key=a.parentElement.tagName+' '+a.parentElement.className+' '+a.className
     if(!groups.has(key))groups.set(key,[])
     let row=[h,t,b?.querySelector('time')?.dateTime,'','','',imageSrc(b?.querySelector('img'))]
     groups.get(key).push(row)
     if(a.closest('article,h2,h3,h4,[class*=title]')||a.querySelector('h2,h3,h4'))add(...row)
    }
    if(rows.size<2)for(let row of [...groups.values()].sort((a,b)=>b.length-a.length)[0]||[])add(...row)
   }
  }
 }
 if(!rows.size)throw Error('Публикации не найдены. Попробуйте адрес раздела новостей или RSS.')
 return {name:label,kind,next:next===base?'':next,items:[...rows.values()].slice(0,300)}
}
async function article(url){
 const [raw,base]=await load(url),d=html(raw)
 d.querySelectorAll('script,style,iframe,noscript,form,svg').forEach(e=>e.remove())
 let root,author='',time=0
 if(/^(www\.)?osu\.ru$/.test(new URL(base).hostname)&&d.querySelector('.newsblock.inside')){
   root=d.querySelector('.newsblock.inside');author=txt(root,'.author');time=parseDate(txt(root,'.newsdate'))
   root.querySelectorAll('h3.news,.author,.newsdate').forEach(e=>e.remove())
 }else{
   root=d.querySelector('#post-content-body,.article__body,.tm-article-body')
   author=txt(d,'[rel=author],.tm-user-info__username')||d.querySelector('meta[name=author]')?.content||''
   time=parseDate(d.querySelector('meta[property="article:published_time"]')?.content||d.querySelector('time')?.dateTime)
   if(!root){
     let info=new Readability(d.cloneNode(true),{charThreshold:100}).parse()
     if(info){root=html(info.content).body;author=author||info.byline||'';time=time||parseDate(info.publishedTime)}
     else root=d.querySelector('article,main')
   }
 }
 if(!root)throw Error('Нет доступного текста')
 root.querySelectorAll('nav,aside,footer,button,.article__inread,.article__quote-link').forEach(e=>e.remove())

 root.querySelectorAll('.article__article,.article__summary,.article__anchor,.article__block[data-type="article"],[hidden],.advertisement').forEach(e=>e.remove())
 const lines=[],photos=[],seen=new Set()
 let buffer=''
 function flush(){
   const value=clean(buffer)
   if(value)lines.push(value)
   buffer=''
 }
 function visit(el){
   if(el.nodeType===3){buffer+=el.nodeValue;return}
   if(el.nodeType!==1||el.matches('figcaption,script,style,noscript,svg'))return
   if(el.tagName==='IMG'){
     if(['width','height'].some(k=>parseInt(el.getAttribute(k))<24)||el.matches('.emoji,.avatar,.icon'))return
     let src=imageUrl(imageSrc(el),base)
     if(!src||seen.has(src))return
     seen.add(src)
     const caption=txt(el.closest('figure')||el,'figcaption')||clean(el.title||el.closest('.photo a')?.title||el.alt).replace(/\s*\[\d+ kb\]$/i,'')
     flush()
     photos.push({at:lines.length,src,caption:caption.slice(0,600),alt:clean(el.alt).slice(0,400)})
     return
   }
   const block=el.matches('div,p,h1,h2,h3,h4,h5,h6,section,figure,li,blockquote,td,br,pre,ul,ol')
   if(block)flush()
   if(el.tagName==='PRE')lines.push(el.textContent)
   else el.childNodes.forEach(visit)
   if(block)flush()
 }
 const lead=d.querySelector('.article__announce img')
 if(lead&&!root.contains(lead))visit(lead)
 visit(root);flush()
 if(lines.join('').length<40&&!photos.length)throw Error('Недостаточно текста')
 const cover=photos[0]?.src||imageUrl(d.querySelector('meta[property="og:image"]')?.content,base)
 if(!photos.length&&cover&&['ria.ru','habr.com'].includes(new URL(base).hostname))photos.push({at:0,src:cover,caption:txt(d,'.media__caption')})
 return {lines,photos,cover,author,time}
}
function imageUrl(value,base){
 if(!value)return ''
 try{
   const u=new URL(value,base)
   if(!/^https?:$/.test(u.protocol)||u.username||u.password||u.port||!u.hostname.includes('.')||/(\.local|\.localhost|\.\d+)$/i.test(u.hostname))return ''
   u.protocol='https:'
   return u.href
 }catch{return ''}
}
function imageSrc(img){
 if(!img)return ''
 const a=img.closest('a')
 const full=a?.getAttribute('href')
 if(/\.(png|webp|jpe?g|gif|avif)(\?|$)/i.test(full))return full
 const osuPath=a?.getAttribute('onclick')?.match(/openWinImage\(["'](\/img\/event\/[^"']+)["']/)?.[1]
 const set=img.dataset.srcset||img.getAttribute('srcset')
 return osuPath||img.dataset.original||img.dataset.src||img.dataset.lazySrc||set?.split(',').pop().trim().split(/\s+/)[0]||img.getAttribute('src')
}
