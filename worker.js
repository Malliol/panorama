const site='https://malliol.github.io'
const headers={'Access-Control-Allow-Origin':site,'Access-Control-Allow-Methods':'POST, OPTIONS','Access-Control-Allow-Headers':'Content-Type','Content-Type':'text/plain; charset=utf-8','X-Content-Type-Options':'nosniff','Cache-Control':'no-store','Content-Security-Policy':"default-src 'none'"}
function fail(msg,status=400){return new Response(msg,{status,headers})}
export default {async fetch(req){
 if(req.headers.get('Origin')!==site)return fail('Panorama',403)
 if(req.method==='OPTIONS')return new Response(null,{headers})
 if(req.method!=='POST'||!req.headers.get('content-type')?.startsWith('application/json')||Number(req.headers.get('content-length'))>4096)return fail('Bad request')
 try{
 let url=new URL((await req.json()).url)
 for(let i=0;i<5;i++){
 const h=url.hostname
 if(!/^https?:$/.test(url.protocol)||url.port||url.username||url.password||!/^([a-z0-9-]+\.)+[a-z]{2,63}$/.test(h)||/(^|\.)(local|localhost|internal|home|lan|workers\.dev)$/.test(h)||url.href.length>3000)return fail('Недопустимый адрес')
 const res=await fetch(url.href,{redirect:'manual',headers:{Accept:'text/html,application/rss+xml,application/atom+xml,application/xml,text/xml','User-Agent':'PanoramaReader/1.0'},signal:AbortSignal.timeout(12000)})
 if([301,302,303,307,308].includes(res.status)){url=new URL(res.headers.get('location'),url);continue}
 if(!res.ok)return fail('Источник ответил HTTP '+res.status,502)
 const type=res.headers.get('content-type')||''
 if(!/html|xml|text\/plain/i.test(type))return fail('Нужна страница HTML, RSS или Atom')
 if(Number(res.headers.get('content-length'))>4000000)return fail('Слишком большая страница')
 let length=0
 const stream=res.body.pipeThrough(new TransformStream({transform(chunk,c){length+=chunk.byteLength;if(length>4000000)throw Error();c.enqueue(chunk)}}))
 return new Response(stream,{headers:{...headers,'X-Page':url.href,'X-Encoding':type.match(/charset=["']?([\w-]+)/i)?.[1]||'','Access-Control-Expose-Headers':'X-Page,X-Encoding'}})
 }
 return fail('Слишком много перенаправлений')
 }catch{return fail('Не удалось загрузить страницу',502)}
}}
