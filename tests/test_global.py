import os,tempfile,unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend import main,accounts,sharedstore,online,global_engine
RING=[[-2.4,35.1],[-2.3,35.1],[-2.3,35.15],[-2.4,35.15],[-2.4,35.1]]
REQ={'polygon':RING,'task':'NDVI','sensor':'Landsat','year':2022,'year2':2026,'scale':30}
class GlobalTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{'COAST_ACCOUNTS_DB':self.tmp.name+'/accounts.db','COAST_ADMIN_EMAIL':'admin@example.test','COAST_ADMIN_PASSWORD':'test-only-admin-password'},clear=False);self.env.start()
        self.settings=patch.multiple(sharedstore,ENABLED=False);self.settings.start()
        self.online=patch.object(online,'ONLINE',False);self.online.start()
        self.admin=TestClient(main.app)
        self.assertEqual(self.admin.post('/api/auth/login',json={'email':'admin@example.test','password':'test-only-admin-password'}).status_code,200)
    def tearDown(self):
        self.online.stop();self.settings.stop();self.env.stop();self.tmp.cleanup()
    def user(self,name,role='user'):
        email=name+'@example.test';password='test-only-password-123'
        r=self.admin.post('/api/global/admin/users',json={'email':email,'name':name,'password':password,'role':role});self.assertEqual(r.status_code,201,r.text)
        c=TestClient(main.app);a=c.post('/api/auth/login',json={'email':email,'password':password});self.assertEqual(a.status_code,200,a.text);return c,r.json()['id']
    def project(self,c):
        r=c.post('/api/global/projects',json={'name':'Study zone','polygon':RING});self.assertEqual(r.status_code,201,r.text);return r.json()['id']
    def test_public_and_roles(self):
        g=TestClient(main.app);self.assertEqual(g.get('/api/global/public').json(),{'projects':[]});self.assertEqual(g.post('/api/global/compute',json=REQ).status_code,401)
        u,uid=self.user('reader');self.assertEqual(u.post('/api/global/compute',json=REQ).status_code,403)
        self.assertEqual(u.get('/api/global/admin/config').status_code,403)
        self.project(u)
        self.assertEqual(self.admin.post('/api/global/admin/roles',json={'name':'analyst','permissions':['compute','projects.create']}).status_code,200)
        self.assertEqual(self.admin.post('/api/global/admin/assign',json={'user_id':uid,'role':'analyst'}).status_code,200)
        self.assertIn('compute',u.get('/api/global/workspace').json()['permissions'])
        self.assertEqual(self.admin.post('/api/global/admin/roles',json={'name':'unsafe','permissions':['accounts.manage']}).status_code,422)
    def test_workflow_ownership(self):
        c,uid=self.user('analyst','sig');other,_=self.user('other','sig');expert,_=self.user('expert','expert');pid=self.project(c)
        layer={'name':'points','data':{'type':'FeatureCollection','features':[{'type':'Feature','geometry':{'type':'Point','coordinates':[-2.35,35.12]},'properties':{'name':'one'}}]}}
        r=c.post('/api/global/projects/'+pid+'/layers',json=layer);self.assertEqual(r.status_code,201,r.text)
        self.assertEqual(other.delete('/api/global/projects/'+pid).status_code,404)
        with patch.object(global_engine,'compute',return_value={'stats':{'area_km2':50,'scale_m':30,'task':'NDVI'},'url':'https://earthengine.googleapis.com/v1/projects/test/maps/test/tiles/{z}/{x}/{y}','legend':{'min':-1,'max':1}}):
            r=c.post('/api/global/compute',json=REQ|{'project_id':pid})
        self.assertEqual(r.status_code,200,r.text);rid=r.json()['id'];self.assertEqual(other.get('/api/global/tiles/'+rid+'/1/0/0.png').status_code,404)
        self.assertEqual(c.post('/api/global/projects/'+pid+'/review/submit').status_code,200)
        self.assertEqual(expert.post('/api/global/projects/'+pid+'/review/approve').status_code,200)
        self.assertEqual(self.admin.post('/api/global/projects/'+pid+'/review/publish').status_code,200)
        p=TestClient(main.app).get('/api/global/public').json()['projects'][0]
        self.assertEqual(p['id'],pid);self.assertNotIn('owner',p);self.assertNotIn('layers',p)
    def test_invalid_geometry(self):
        c,_=self.user('sig','sig')
        for ring in ([[-2.4,35.1],[-2.3,35.15],[-2.4,35.15],[-2.3,35.1]], [[0,0],[10,0],[10,10],[0,0]]):
            self.assertEqual(c.post('/api/global/compute',json=REQ|{'polygon':ring}).status_code,422)
        self.assertEqual(c.post('/api/global/compute',json=REQ|{'training':[{'coordinates':[0,0],'class_id':0}]}).status_code,422)
if __name__=='__main__':unittest.main()
