"""
<plugin key="GenericThermostat" name="Generic Thermostat" author="4D" version="1.0.3">
    <description>
        <h2>Generic Thermostat / Termostat generic</h2>
        <p>Temperature IDX list separated by commas / IDX senzori separați prin virgulă. Celsius only / Doar Celsius.</p>
        <p>Use a dedicated On/Off switch / Folosiți un releu dedicat. Setpoint 0 = internal / propriu.</p>
        <p>Cold = start below target, Hot = stop above / Cold = diferență pornire, Hot = diferență oprire.</p>
        <p>Minimum ON/OFF = minimum run/rest minutes / minute minime pornit/oprit. Timeout = maximum sensor age / vechime maximă. 0 = disabled / dezactivat.</p>
        <p>Enter the local HTTP port for live control. For HTTPS use a trusted URL such as https://localhost:8443. Select the language separately.</p>
        <p>Introdu portul HTTP local pentru control real. Verifică IDX-ul releului înainte de salvare. Alege limba din listă.</p>
    </description>
    <params>
        <param field="Address" label="Temperature Sensor IDX (comma separated)" width="280px" required="true" default=""/>
        <param field="Port" label="Heating Switch IDX" width="100px" required="true" default="0"/>
        <param field="Username" label="Setpoint IDX (0 = internal)" width="100px" default="0"/>
        <param field="Mode1" label="Cold Tolerance (C)" width="80px" required="true" default="0.3"/>
        <param field="Mode2" label="Hot Tolerance (C)" width="80px" required="true" default="0.2"/>
        <param field="Mode3" label="Minimum ON Time (min)" width="80px" required="true" default="5"/>
        <param field="Mode4" label="Minimum OFF Time (min)" width="80px" required="true" default="5"/>
        <param field="Mode5" label="Sensor Timeout (min)" width="80px" required="true" default="120"/>
        <param field="Password" label="Domoticz API Port" width="220px" required="true" default=""/>
        <param field="Mode6" label="Language" width="150px">
            <options>
                <option label="English" value="EN" default="true"/>
                <option label="Română" value="RO"/>
            </options>
        </param>
    </params>
</plugin>
"""
import Domoticz
import os,json,time,subprocess,tempfile,shutil
import vt_engine as engine

words={
 1:('Thermostat ON/OFF','Termostat ON/OFF'),
 2:('Thermostat Setpoint','Temperatură dorită'),
 3:('Average Temperature','Temperatură medie'),
 4:('Thermostat Status','Stare termostat'),
 5:('Valid temp sensors','Senzori de temperatură valizi'),
 'checking':('Start blocked - checking sensors','Pornire blocată - verific senzori'),
 'disabled':('Disabled','Dezactivat'),
 'sensor':('Sensor error','Eroare senzori'),
 'target':('Setpoint error','Eroare temperatură dorită'),
 'relay':('Switch error','Eroare releu'),
 'heat':('Heating','Încălzire activă'),
 'idle':('Idle','În așteptare'),
 'minon':('Waiting - minimum ON time','Așteptare - timp minim de funcționare'),
 'minoff':('Waiting - minimum OFF time','Așteptare - timp minim de repaus'),
 'api':('API error','Eroare API'),
 'config':('Configuration error','Eroare configurare'),
 'start':('Checking devices','Verific dispozitivele'),
 'on':('Starting','Comandă pornire'),
 'off':('Stopping','Comandă oprire'),
 'stop':('Plugin stopped','Plugin oprit'),
 'unconfirmed':('Command unconfirmed','Comandă neconfirmată')
}

class Thermostat:
    def __init__(self):
        self.proc=None
        self.ready=False
        self.last=None
        self.next=0
        self.refresh=0
        self.pending=None
        self.retry=0
        self.previous=''
        self.verified=False
        self.sim=True
        self.shadow=False
        self.api_failure_since = None
        self.partial_ids=None
        self.count_pending=None

    def tr(self,k):
        return words[k][self.lang]

    def status(self,key,extra=''):
        msg=('[SIM] ' if self.sim else '')+self.tr(key)+extra
        if 4 in Devices and Devices[4].sValue!=msg:
            Devices[4].Update(nValue=0,sValue=msg)
        if key!=self.previous:
            log=Domoticz.Error if key in ('api','config','sensor','target','relay','unconfirmed') else Domoticz.Log
            log(msg)
            self.previous=key

    def start(self):
        setting=Parameters.get('Mode6','').strip()
        endpoint=(Parameters.get('Password') or '').strip()
        language=setting
        if not endpoint:
            # Use the optional local configuration when no port is set.
            endpoint,_,language=setting.partition(',')
        elif setting not in ('EN','RO','') or ',' in endpoint or endpoint.upper() in ('EN','RO'):
            raise ValueError('Check API port and language')
        self.lang=int((language or endpoint).strip().upper()=='RO')
        self.home=Parameters['HomeFolder']
        self.python=shutil.which('python3') or '/usr/bin/python3'
        self.base=''
        config=os.path.join(self.home,'api.json')
        if os.path.isfile(config):
            with open(config,encoding='utf8') as f:
                self.sim=json.load(f).get('simulation',True) is not False
        if endpoint.upper() not in ('','EN','RO'):
            from urllib.parse import urlsplit
            endpoint=endpoint.strip()
            if endpoint.isdecimal():
                endpoint='http://127.0.0.1:'+endpoint
            u=urlsplit(endpoint)
            if (u.scheme not in ('http','https') or u.hostname not in ('127.0.0.1','localhost','::1')
                or not u.port or u.username is not None or u.path not in ('','/') or u.query or u.fragment):
                raise ValueError('API port')
            self.base=endpoint.rstrip('/')
            self.sim=False
        self.c=engine.settings(Parameters)
        if not os.path.isfile(self.python):
            raise ValueError('python3')
        specs={1:dict(TypeName='Switch'),3:dict(TypeName='Temperature'),4:dict(TypeName='Text'),5:dict(TypeName='Text')}
        if not self.c['target']:
            specs[2]=dict(Type=242,Subtype=1,Options={'ValueStep':'0.1','ValueMin':'5','ValueMax':'35','ValueUnit':'°C'})
        for u,spec in specs.items():
            if u not in Devices:
                Domoticz.Device(Unit=u,Name=self.tr(u),Used=1,**spec).Create()
                if u==2:
                    Devices[u].Update(nValue=0,sValue='23.0')
                elif u==1:
                    Devices[u].Update(nValue=0,sValue='Off')
            d=Devices[u]
            old=words[u][1-self.lang]
            if d.Name in (old,Parameters['Name']+' - '+old):
                d.Update(nValue=d.nValue,sValue=d.sValue,Name=d.Name[:-len(old)]+self.tr(u))
        self.ids=list(self.c['ids'])
        if self.c['target']:
            self.ids.append(self.c['target'])
        self.ids.append(self.c['relay'])
        if set(self.ids).intersection(int(d.ID) for d in Devices.values()):
            raise ValueError('IDX')
        self.ready=True
        Domoticz.Heartbeat(1)
        self.status('start')
        self.tick()

    def launch(self,job):
        if self.base:
            job["base"]=self.base
        self.job=job
        self.out=tempfile.TemporaryFile()
        try:
            self.proc=subprocess.Popen([self.python,os.path.join(self.home,'vt_http.py'),json.dumps(job)],
                stdin=subprocess.DEVNULL,stdout=self.out,stderr=subprocess.DEVNULL)
        except Exception:
            self.out.close()
            raise
        self.deadline=time.monotonic()+(4 if 'cmd' in job else 10)

    def send(self,want):
        now=time.monotonic()
        if self.sim:
            self.shadow=want
            self.last=want
            self.changed=now
            self.status('on' if want else 'off')
            return
        if self.pending==want and now<self.retry:
            self.status('unconfirmed' if self.previous!='api' else 'api')
            return
        self.launch(dict(cmd='On' if want else 'Off',idx=self.c['relay']))
        self.pending=want
        self.retry=now+12
        self.status('on' if want else 'off')

    def sensor_count(self,count=None):
        if 5 not in Devices:
            return
        d=Devices[5]
        value='N/A' if count is None else '%d/%d'%(count,len(self.c['ids']))
        now=time.monotonic()
        # Filter short drops only in the indicator. Never cache control data.
        total=len(self.c['ids'])
        if (d.sValue and d.sValue!=value and
            (count is None or (0<count<total and d.sValue=='%d/%d'%(total,total)))):
            if self.count_pending!=value:
                self.count_pending=value
                self.count_since=now
            if now-self.count_since<60:
                return
        self.count_pending=None
        if d.sValue!=value or now>=getattr(self,'count_refresh',0):
            d.Update(nValue=0,sValue=value)
            self.count_refresh=now+240

    def fail(self,detail='worker failed or timed out'):
        if 'cmd' not in self.job:
            self.partial_ids=None
            self.sensor_count()
        self.status('api',' - '+(self.base or 'api.json/default')+' '+detail)
        self.next=time.monotonic()+5
        if self.verified and not self.sim and self.proc is None and (self.pending is not False or time.monotonic()>=self.retry):
            self.send(False)

    def process(self,rows):
        now=time.monotonic()
        c=self.c
        stamp=time.time()
        temp,count=engine.average(rows,c,stamp)
        incomplete=any(str(i) not in rows or '_error' in rows[str(i)] for i in c['ids'])
        blocked=incomplete
        if not incomplete and 0<count<len(c['ids']):
            valid=tuple(i for i in c['ids'] if engine.average(rows,dict(c,ids=[i]),stamp)[1])
            if valid!=self.partial_ids:
                self.partial_ids=valid
                self.partial_since=now
            blocked=now-self.partial_since<60
        else:
            self.partial_ids=None
        self.sensor_count(None if incomplete else count)
        d=Devices[3]
        if temp is None:
            if not d.TimedOut:
                d.Update(nValue=0,sValue=d.sValue,TimedOut=1)
        else:
            val=f'{temp:.2f}'
            if d.sValue!=val or d.TimedOut or now>=self.refresh:
                d.Update(nValue=0,sValue=val,TimedOut=0)
                self.refresh=now+240
        r=rows.get(str(c['relay']),{})
        if not r or '_error' in r:
            error = r.get('_error', 'missing')
            unavailable = all(
                rows.get(str(i), {}).get('_error') == 'TimeoutError'
                for i in c['ids']
            )

            if (error == 'TimeoutError'
                    and self.verified
                    and self.last is True
                    and self.pending is None
                    and Devices[1].nValue == 1
                    and (temp is not None or unavailable)):

                if self.api_failure_since is None:
                    self.api_failure_since = now

                elapsed = now - self.api_failure_since

                if elapsed < 60:
                    msg = ('Comunicare API intrerupta - reincercare'
                           if self.lang else
                           'API communication timeout - retrying')
                    self.status('api', ' - ' + msg)
                    self.next = now + 2
                    return

            self.fail('IDX %s: %s' %
                      (c['relay'], error))
            return

        self.api_failure_since = None
        if r.get('SwitchType')!='On/Off' or str(r.get('HardwareID'))==str(Parameters['HardwareID']):
            self.verified=False
            self.status('relay')
            return
        self.verified=True
        on={'On':True,'Off':False}.get(r.get('Status')) if engine.available(r) else None
        if self.sim and on is not None:
            on=self.shadow
        if on is not None and on==self.pending:
            self.pending=None
        if on is None or on!=self.last:
            self.last=on
            self.changed=now
            if on and not hasattr(self,'seen'):
                try:
                    age=time.time()-time.mktime(time.strptime(r['LastUpdate'],'%Y-%m-%d %H:%M:%S'))
                    self.changed-=max(0,age)
                except (KeyError,ValueError,TypeError):
                    pass
            self.seen=True
        target=None
        try:
            if c['target']:
                t=rows.get(str(c['target']),{})
                if engine.available(t):
                    target=engine.number(t.get('SetPoint',t.get('Setpoint')),5,35)
            else:
                target=engine.number(Devices[2].sValue,5,35)
        except (ValueError,TypeError):
            pass
        enabled=Devices[1].nValue==1
        want,key=engine.decide(c,enabled,on,temp,target,now-self.changed)
        if on is False and blocked and (want or key=='minoff'):
            want,key=False,'checking'
        if on!=want or (not want and self.pending is True):
            self.send(want)
        else:
            self.status(key)
        self.next=now+4

    def tick(self):
        if not self.ready:
            return
        now=time.monotonic()
        if self.proc is not None:
            if self.proc.poll() is None:
                if now>self.deadline:
                    self.proc.kill()
                return
            rc=self.proc.returncode
            self.proc=None
            with self.out as f:
                f.seek(0)
                if rc:
                    self.fail()
                    return
                result=json.load(f)
            if '_error' in result:
                self.fail('IDX %s: %s'%(self.job.get('idx','?'),result['_error']))
                return
            if 'cmd' not in self.job:
                self.process(result)
                return
            self.next=0
        if now>=self.next:
            self.launch(dict(ids=self.ids))

    def command(self,u,cmd,level):
        if not self.ready:
            return
        if u==1 and cmd.lower() in ('on','off'):
            active=cmd.lower()=='on'
            Devices[1].Update(nValue=int(active),sValue='On' if active else 'Off')
            if not active and self.verified:
                if self.proc and self.job.get('cmd')=='Off':
                    return
                self.cancel()
                self.retry=0
                self.send(False)
        elif u==2 and not self.c['target'] and cmd.lower() in ('set level','set setpoint','setpoint'):
            try:
                value=engine.number(level,5,35)
            except ValueError:
                self.status('target')
                return
            Devices[2].Update(nValue=0,sValue=f'{value:.1f}')
        self.next=0
        self.tick()

    def cancel(self):
        if self.proc:
            if self.proc.poll() is None:
                self.proc.kill()
            self.proc.wait(timeout=1)
            self.out.close()
            self.proc=None

vt=Thermostat()
def onStart():
    global vt
    vt=Thermostat()
    try:
        vt.start()
    except Exception as e:
        vt.ready=False
        vt.status('config',' ('+type(e).__name__+')')

def onHeartbeat():
    try:
        vt.tick()
    except Exception as e:
        vt.partial_ids=None
        vt.sensor_count()
        vt.status('api',' ('+type(e).__name__+')')
        vt.next=time.monotonic()+5

def onCommand(Unit,Command,Level,Color):
    vt.command(Unit,Command,Level)

def onStop():
    vt.ready=False
    vt.cancel()
    Domoticz.Log(vt.tr('stop'))
