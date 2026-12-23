"""Local TourOps dispatcher: recover, record specific consent, publish plan snapshot."""
import argparse,copy,json,os,tempfile,threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from tour_ops import ROOT,solve,time
from live_ops import event,recover,live_snapshot

class Dispatcher:
    def __init__(self,path):
        self.path=Path(path);self.lock=threading.RLock()
        self.state=json.loads(self.path.read_text()) if self.path.exists() else {'data':json.loads((ROOT/'examples/tours.json').read_text()),'absent':[],'blocked':[],'audit':[],'draft':None,'published':None}
    def action(self,action,p):
        with self.lock:
            s=copy.deepcopy(self.state)
            if action=='clock':
                clock=p['clock'];time(clock)
                if s.get('clock') and time(clock)<time(s['clock']):raise ValueError('demo clock cannot move backwards')
                s['clock']=clock
            elif action=='event':
                if s.get('clock') and time(p['at'])<time(s['clock']):raise ValueError('event before demo clock')
                event(s,p);s['clock']=p['at']
            elif action=='recover':
                s['absent']=p.get('absent',[]);s['blocked']=p.get('blocked',[])
            elif action=='consent':
                b=next(b for b in s['data']['bookings'] if b['id']==p['booking'])
                candidates=list(b['variants'])
                if s.get('draft'):candidates+=s['draft'].get('available_variants',{}).get(b['id'],[])
                candidates+=list(s.get('approved_generated',{}).get(b['id'],{}).values())
                variant=next((v for v in candidates if v['id']==p['variant']),None)
                if not variant or not p.get('evidence','').strip():raise ValueError('variant and consent evidence required')
                if p.get('approved') and '@' in variant['id']:s.setdefault('approved_generated',{}).setdefault(b['id'],{})[variant['id']]=variant

                approved=s['data'].setdefault('approved_variants',{}).setdefault(b['id'],[])
                if p.get('approved'): 
                    if p['variant'] not in approved:approved.append(p['variant'])
                elif p['variant'] in approved:approved.remove(p['variant'])
            elif action=='publish':
                if not s['draft']:raise ValueError('recover a plan first')
                if s['draft']['unserved'] and not p.get('acknowledge'):raise ValueError('acknowledge unresolved bookings')
                selected=s['draft']
                if p.get('strategy'):
                    selected=next((x for x in s['draft'].get('strategies',[]) if x['mode']==p['strategy']),None)
                    if selected is None:raise ValueError('unknown strategy')
                    if selected['unserved'] and not p.get('acknowledge'):raise ValueError('acknowledge unresolved bookings')
                s['published']={'at':datetime.now().astimezone().isoformat(),'plan':selected,'absent':s['absent'],'blocked':s['blocked'],'stale':False}
            else:raise ValueError('unknown action')
            if action!='publish':
                s['draft']=recover(s,s['clock']) if s.get('clock') else solve(s['data'],s['absent'],s['blocked'])
                if s['published'] and not (action=='event' and p['event'] in ('guide_ready','guide_departed','guide_arrived','customer_arrived','contact_attempt')):s['published']['stale']=True
            s['audit'].append({'action':action,'details':p,'at':datetime.now().astimezone().isoformat()})
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w',dir=self.path.parent,delete=False) as f:json.dump(s,f,indent=2);fn=f.name
            os.replace(fn,self.path);self.state=s
            return s

def serve(path,port):
    store=Dispatcher(path)
    class Handler(BaseHTTPRequestHandler):
        def send(self,status,value,ctype='application/json'):
            body=json.dumps(value).encode() if ctype=='application/json' else value
            self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(body)
        def allowed(self):return self.headers.get('Host') in (f'127.0.0.1:{port}',f'localhost:{port}')
        def do_GET(self):
            if not self.allowed():return self.send(403,{'error':'local host only'})
            if self.path=='/':return self.send(200,(ROOT/'web/index.html').read_bytes(),'text/html; charset=utf-8')
            if self.path=='/api/state':
                with store.lock:return self.send(200,store.state)
            self.send(404,{'error':'not found'})
        def do_POST(self):
            if not self.allowed() or self.headers.get('Origin') not in (None,f'http://127.0.0.1:{port}',f'http://localhost:{port}') or self.headers.get('Content-Type')!='application/json':return self.send(403,{'error':'local JSON only'})
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=100000:raise ValueError('invalid request size')
                self.send(200,store.action(self.path.removeprefix('/api/'),json.loads(self.rfile.read(length))))
            except (ValueError,KeyError,TypeError,StopIteration,RuntimeError) as e:self.send(400,{'error':str(e) or 'not found'})
    print(f'TourOps: http://127.0.0.1:{port}',flush=True);ThreadingHTTPServer(('127.0.0.1',port),Handler).serve_forever()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--state',default=str(ROOT/'runtime/state.json'));p.add_argument('--port',type=int,default=8766);a=p.parse_args();serve(a.state,a.port)
