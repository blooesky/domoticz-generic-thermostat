import sys,unittest,types,time,tempfile,threading,json,shutil
from http.server import BaseHTTPRequestHandler,HTTPServer
from urllib.parse import parse_qs,urlsplit
from pathlib import Path
import xml.etree.ElementTree as ET
import vt_engine as e
sys.modules['Domoticz']=types.SimpleNamespace(Log=print,Error=print,Heartbeat=lambda n:None)
import plugin as p
base=dict(Name='VT',HardwareID='6',Port='33',Username='0',Address='11,22,11',
          Mode1='0.3',Mode2='0.2',Mode3='5',Mode4='5',Mode5='30',Mode6='EN')
c=e.settings(base)
class Tests(unittest.TestCase):
    def test_manifest(self):
        metadata=ET.fromstring(p.__doc__)
        self.assertEqual((metadata.get("key"),metadata.get("name"),metadata.get("version")),("GenericThermostat","Generic Thermostat","1.0.0"))
        self.assertEqual(len(ET.fromstring(p.__doc__).find('params')),10)
    def test_separate_fields(self):
        params=ET.fromstring(p.__doc__).find('params')
        fields={item.get('label'):item for item in params}
        self.assertEqual(fields['Domoticz API Port'].get('field'),'Password')
        self.assertEqual([o.get('value') for o in fields['Language'].find('options')],['EN','RO'])
        cfg=e.settings(dict(base,Address='91, 134',Port='129',Password='8092',Mode6='RO'))
        self.assertEqual((cfg['ids'],cfg['relay'],cfg['target']),([91,134],129,0))
    def test_start(self):
        self.assertEqual(e.decide(c,True,False,22.7,23,300),(True,'heat'))
    def test_stop(self):
        self.assertEqual(e.decide(c,True,True,23.2,23,300),(False,'idle'))
    def test_band(self):
        for on in (True,False):
            self.assertEqual(e.decide(c,True,on,23,23,600)[0],on)
    def test_minimum(self):
        self.assertEqual(e.decide(c,True,True,24,23,299)[1],'minon')
        self.assertEqual(e.decide(c,True,False,20,23,299)[1],'minoff')
    def test_override(self):
        for args in [(False,True,20,23),(True,True,None,23),(True,True,20,None)]:
            self.assertFalse(e.decide(c,*args,0)[0])
    def test_zero(self):
        for on in (True,False):
            self.assertFalse(e.decide(dict(c,cold=0,hot=0),True,on,23,23,600)[0])
    def test_avg(self):
        now=time.time()
        rows={'11':dict(Temp=21,LastUpdate=time.strftime('%Y-%m-%d %H:%M:%S')),
              '22':dict(Temp=25,LastUpdate='2020-01-01 10:00:00')}
        self.assertEqual(e.average(rows,c,now),(21,1))
        self.assertEqual(e.average(rows,dict(c,timeout=0),now),(23,2))
        rows['11']['HaveTimeout']=True
        self.assertEqual(e.average(rows,c,now),(None,0))
        rows['11'].update(HaveTimeout=False,Temp='nan')
        self.assertEqual(e.average(rows,c,now),(None,0))
    def test_invalid(self):
        for bad in [dict(Port='11'),dict(Username='33'),dict(Mode3='-1'),dict(Mode1='nan')]:
            self.assertRaises(ValueError,e.settings,dict(base,**bad))
    def test_http(self):
        state={'11':dict(Temp=20),'22':dict(Temp=22),'33':dict(Status='Off',SwitchType='On/Off'),'44':dict(SetPoint=19)}
        commands=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*a): pass
            def do_GET(self):
                q=parse_qs(urlsplit(self.path).query)
                result=[]
                if q['param']==['switchlight']:
                    i=q['idx'][0]
                    commands.append((i,q['switchcmd'][0]))
                    state[i]['Status']=commands[-1][1]
                else:
                    i=q['rid'][0]
                    result=[dict(state[i],idx=i,LastUpdate=time.strftime('%Y-%m-%d %H:%M:%S'))]
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(dict(status='OK',result=result)).encode())
        class Dev:
            def __init__(self,**kw):
                self.__dict__.update(kw)
                self.ID=100+self.Unit
                self.sValue=''
                self.nValue=self.TimedOut=0
            def Create(self): p.Devices[self.Unit]=self
            def Update(self,**kw): self.__dict__.update(kw)
        def cycle():
            p.vt.next=0
            p.vt.tick()
            for _ in range(10):
                if not p.vt.proc: return
                p.vt.proc.wait(timeout=5)
                p.vt.tick()
            self.fail('poll loop')
        with tempfile.TemporaryDirectory() as home, HTTPServer(('127.0.0.1',0),Handler) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            shutil.copy(Path(__file__).with_name('vt_http.py'),home)
            p.Devices={}
            p.Domoticz.Device=Dev
            p.Parameters=dict(base,Mode3='0',Mode4='0',HomeFolder=home)
            config=Path(home)/'api.json'
            url='http://127.0.0.1:'+str(server.server_port)
            config.write_text(json.dumps(dict(url=url)))
            p.onStart()
            p.onCommand(1,'On',0,'')
            cycle()
            self.assertEqual(p.Devices[5].Name,'Valid temp sensors')
            self.assertEqual(p.Devices[5].sValue,'2/2')
            cycle()
            self.assertEqual(p.Devices[4].sValue,'[SIM] Heating')
            self.assertTrue(p.vt.shadow)
            self.assertFalse(commands)
            p.onCommand(2,'Set Level',24.5,'')
            p.onStop()
            config.unlink()
            p.Parameters.update(Password=str(server.server_port),Mode6='RO')
            p.onStart()
            cycle()
            self.assertEqual(commands,[('33','On')])
            self.assertEqual(p.Devices[2].sValue,'24.5')
            self.assertEqual(p.Devices[3].Name,'Temperatură medie')
            self.assertEqual(p.Devices[3].sValue,'21.00')
            self.assertEqual(p.Devices[5].sValue,'2/2')
            self.assertNotIn('/2',p.Devices[4].sValue)
            state['11']['HaveTimeout']=True
            state['22']['HaveTimeout']=True
            cycle()
            self.assertEqual(commands[-1],('33','Off'))
            self.assertTrue(p.Devices[3].TimedOut)
            self.assertEqual(p.Devices[5].sValue,'0/2')
            self.assertNotIn('/2',p.Devices[4].sValue)
            state['11']['HaveTimeout']=False
            cycle()
            self.assertEqual(p.Devices[5].sValue,'1/2')
            self.assertNotIn('/2',p.Devices[4].sValue)
            self.assertEqual(commands[-1],('33','On'))
            p.onCommand(1,'Off',0,'')
            cycle()
            self.assertEqual(commands[-1],('33','Off'))
            p.onStop()
            p.Parameters.update(Username='44')
            p.onStart()
            p.onCommand(1,'On',0,'')
            cycle()
            self.assertIn('așteptare',p.Devices[4].sValue)
            p.onStop()
            p.Parameters.update(Password='',Mode6=str(server.server_port)+',RO')
            p.onStart()
            self.assertEqual((p.vt.base,p.vt.lang,p.vt.sim),(url,1,False))
            p.onStop()
            self.assertEqual(p.Devices[5].Name,'Senzori de temperatură valizi')
            p.vt.sensor_count()
            self.assertEqual(p.Devices[5].sValue,'N/A')
            server.shutdown()
if __name__=='__main__': unittest.main()
