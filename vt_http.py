"""One bounded job, launched outside the Domoticz interpreter."""
import base64,json,sys,os
from urllib import request,parse,error

class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

opener=request.build_opener(request.ProxyHandler({}),NoRedirect())
cfg={}
path=os.path.join(os.path.dirname(os.path.abspath(__file__)),'api.json')
if os.path.isfile(path):
    with open(path,encoding='utf8') as f:
        cfg=json.load(f)
job=json.loads(sys.argv[1]) if __name__=='__main__' else {}
base=job.get('base') or cfg.get('url','http://127.0.0.1:8080').rstrip('/')
if parse.urlsplit(base).hostname not in ('127.0.0.1','localhost','::1'):
    raise ValueError('Loopback only')

def api(param,**kw):
    url=base+'/json.htm?'+parse.urlencode(dict(type='command',param=param,**kw))
    req=request.Request(url)
    if cfg.get('username'):
        pair=cfg['username']+':'+cfg['password']
        req.add_header('Authorization','Basic '+base64.b64encode(pair.encode()).decode())
    with opener.open(req,timeout=2) as r:
        data=json.load(r)
    if data.get('status')!='OK':
        raise ValueError('API')
    return data

def describe(exc):
    if isinstance(exc,error.HTTPError):
        return 'HTTP '+str(exc.code)
    if isinstance(exc,error.URLError):
        return type(exc.reason).__name__
    if isinstance(exc,(KeyError,IndexError)):
        return 'device missing or inaccessible'
    return type(exc).__name__

def get(i):
    try:
        d=api('getdevices',rid=i)['result'][0]
        if int(d['idx'])!=i:
            raise ValueError('IDX')
        return {k:d[k] for k in ('Temp','Status','HaveTimeout','LastUpdate','SetPoint','Setpoint','HardwareID','SwitchType') if k in d}
    except error.HTTPError as e:
        return {'_error':describe(e)}
    except Exception as e:
        return {'_error':describe(e)}

if __name__=='__main__':
    if 'cmd' in job:
        if not job.get('base') and cfg.get('simulation',True) is not False:
            raise ValueError('Simulation')
        try:
            api('switchlight',idx=job['idx'],switchcmd=job['cmd'])
        except Exception as exc:
            print(json.dumps({'_error':describe(exc)}))
            sys.exit(0)
        print('{}')
    else:
        print(json.dumps({i:get(i) for i in job['ids']}))
