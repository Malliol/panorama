from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import urllib3, socket, ipaddress, json, re, certifi
from pathlib import Path
from urllib.parse import urljoin,urlsplit,quote
ROOT=Path(__file__).parent
def get(url):
 for _ in range(5):
  u=urlsplit(url)
  if u.scheme not in ('http','https') or not u.hostname or u.username or u.password or u.port not in (None,80 if u.scheme=='http' else 443) or '\\' in url: raise ValueError()
  host=u.hostname.encode('idna').decode()
  ips=[v[4][0] for v in socket.getaddrinfo(host,None,socket.AF_INET)]
  if not ips or not all(ipaddress.ip_address(i).is_global and not ipaddress.ip_address(i).is_multicast for i in ips):raise ValueError()
  pool=urllib3.HTTPSConnectionPool(ips[0],server_hostname=host,assert_hostname=host,ca_certs=certifi.where()) if u.scheme=='https' else urllib3.HTTPConnectionPool(ips[0])
  with pool:
   path=quote((u.path or '/')+('?'+u.query if u.query else ''),safe='/%?=&:;,+@!$()')
   r=pool.urlopen('GET',path,headers={'Host':host,'User-Agent':'PanoramaReader/1.0'},timeout=urllib3.Timeout(connect=5,read=12),redirect=False,retries=False,preload_content=False)
   if r.status in (301,302,303,307,308):
    url=urljoin(url,r.headers['location']);continue
   if r.status!=200:raise RuntimeError('HTTP '+str(r.status))
   typ=r.headers.get('Content-Type','')
   if not re.search('html|xml|text/plain',typ,re.I):raise ValueError()
   data=r.read(4000001)
   if len(data)>4000000:raise ValueError()
   enc=re.search('charset=["\\x27]?([\\w-]+)',typ,re.I)
   return data,quote(url,safe=':/?&=+%'),enc[1] if enc else ''
 raise ValueError()
class Handler(BaseHTTPRequestHandler):
 def send(self,data,typ,**headers):
  self.send_response(200);self.send_header('Content-Type',typ);self.send_header('Cache-Control','no-store')
  for k,v in headers.items():self.send_header(k,v)
  self.end_headers();self.wfile.write(data)
 def do_GET(self):
  f=self.path.split('?')[0]
  if f in ('/','/index.html','/Readability.js','/reader.js','/progress.js'):
   self.send((ROOT/(f[1:] or 'index.html')).read_bytes(),('text/javascript' if f.endswith('.js') else 'text/html')+';charset=utf-8')
  
  else:self.send_error(404)
 def do_POST(self):
  if self.path!='/fetch' or self.headers.get('Origin') not in ('http://127.0.0.1:8791','http://localhost:8791') or self.headers.get('Host') not in ('127.0.0.1:8791','localhost:8791') or self.headers.get('Content-Type')!='application/json':return self.send_error(403)
  try:
   n=int(self.headers['Content-Length'])
   if not 0<n<=4096:raise ValueError()
   data,url,enc=get(json.loads(self.rfile.read(n))['url'])
   self.send(data,'text/plain',**{'X-Page':url,'X-Encoding':enc})
  except Exception as e:self.send_error(502,str(e) if isinstance(e,RuntimeError) else 'Source unavailable')
if __name__=='__main__':ThreadingHTTPServer(('127.0.0.1',8791),Handler).serve_forever()

