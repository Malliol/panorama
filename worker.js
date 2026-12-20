const site='https://malliol.github.io'
const headers={'Access-Control-Allow-Origin':site,'Access-Control-Allow-Methods':'POST, OPTIONS','Access-Control-Allow-Headers':'Content-Type','Content-Type':'text/plain; charset=utf-8','X-Content-Type-Options':'nosniff','Cache-Control':'no-store','Content-Security-Policy':"default-src 'none'"}
function fail(msg,status=400){return new Response(msg,{status,headers})}
export default {async fetch(req,env,ctx){
 if(req.headers.get('Origin')!==site)return fail('Panorama',403)
 if(req.method==='OPTIONS')return new Response(null,{headers})
 if(req.method!=='POST'||!req.headers.get('content-type')?.startsWith('application/json')||Number(req.headers.get('content-length'))>4096)return fail('Bad request')
 try{
 const {url:target,image}=await req.json()
 let url=new URL(target),key
 if(image===true){
   key=new Request(new URL('/photo-v1?url='+encodeURIComponent(url.href),req.url))
   const hit=await caches.default.match(key)
   if(hit)return photoResponse(hit,'HIT')
 }
 for(let i=0;i<5;i++){
 const h=url.hostname
 if(!/^https?:$/.test(url.protocol)||url.port||url.username||url.password||!/^([a-z0-9-]+\.)+[a-z]{2,63}$/.test(h)||/(^|\.)(local|localhost|internal|home|lan|workers\.dev)$/.test(h)||url.href.length>3000)return fail('Недопустимый адрес')
 const res=await fetch(url.href,{redirect:'manual',headers:{Accept:key?'image/avif,image/webp,image/png,image/jpeg,image/gif':'text/html,application/rss+xml,application/atom+xml,application/xml,text/xml','User-Agent':'PanoramaReader/1.0'},signal:AbortSignal.timeout(12000)})
 if([301,302,303,307,308].includes(res.status)){url=new URL(res.headers.get('location'),url);continue}
 if(!res.ok)return fail('Источник ответил HTTP '+res.status,502)
 const type=res.headers.get('content-type')||''
 if(key)return await photo(res,type,key,ctx)
 if(!/html|xml|text\/plain/i.test(type))return fail('Нужна страница HTML, RSS или Atom')
 if(Number(res.headers.get('content-length'))>4000000)return fail('Слишком большая страница')
 let length=0
 const stream=res.body.pipeThrough(new TransformStream({transform(chunk,c){length+=chunk.byteLength;if(length>4000000)throw Error();c.enqueue(chunk)}}))
 return new Response(stream,{headers:{...headers,'X-Page':url.href,'X-Encoding':type.match(/charset=["']?([\w-]+)/i)?.[1]||'','Access-Control-Expose-Headers':'X-Page,X-Encoding'}})
 }
 return fail('Слишком много перенаправлений')
 }catch{return fail('Не удалось загрузить страницу',502)}
}}

function photoResponse(res,state){
 return new Response(res.body,{headers:{...headers,'Content-Type':res.headers.get('Content-Type'),'X-Photo-Cache':state,'Access-Control-Expose-Headers':'X-Photo-Cache'}})
}
async function photo(res,type,key,ctx){
 const mime=type.split(';')[0].trim().toLowerCase()
 if(!/^image\/(jpeg|png|gif|webp|avif)$/.test(mime))return fail('Expected image',415)
 const max=8*1024*1024
 if(Number(res.headers.get('content-length'))>max)return fail('Image too large',413)
 const parts=[]
 let size=0
 for await(const part of res.body){
   size+=part.byteLength
   if(size>max)return fail('Image too large',413)
   parts.push(part)
 }
 if(!size)return fail('Empty image',415)
 const bytes=new Blob(parts,{type:mime})
 const ttl=res.headers.get('cache-control')||''
 const lifetime=Math.min(86400,Number(ttl.match(/(?:s-maxage|max-age)=(\d+)/i)?.[1]??86400))
 if(!lifetime||/no-store|no-cache|private/i.test(ttl)||res.headers.has('set-cookie')||res.headers.get('vary')==='*')
   return photoResponse(new Response(bytes),'BYPASS')
 const entry=new Response(bytes,{headers:{'Content-Type':mime,'Cache-Control':'public, max-age='+lifetime}})
 ctx.waitUntil(caches.default.put(key,entry.clone()).catch(()=>{}))
 return photoResponse(entry,'MISS')
}
