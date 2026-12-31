"""Tests de routage et de planches. Les valeurs de test ne sont jamais publiées."""
import time
import unittest
from unittest.mock import patch
from io import BytesIO
from PIL import Image
from fastapi.testclient import TestClient
from backend.main import app,s2jobs
from backend import sentinel
class SentinelTests(unittest.TestCase):
    def test_contract(self):
        self.assertEqual(sentinel.YEARS,(2022,2023,2024,2025,2026))
        self.assertEqual(len(sentinel.PERIODS),5)
        self.assertEqual(sentinel.METHODS,{'NDWI':10,'MNDWI':20})
    def test_offline(self):
        with patch("backend.accounts.user_from_request", return_value={"id":"test-sig","role":"sig"}), TestClient(app) as c,patch('backend.engine.status',return_value={'ready':False,'message':'test offline'}):
            self.assertEqual(c.post('/api/sentinel/jobs',json={'method':'NDWI'}).status_code,503)
            self.assertEqual(c.post('/api/sentinel/jobs',json={'method':'RF'}).status_code,422)
    def test_job_and_map(self):
        f=BytesIO();Image.new('RGBA',(400,212),(138,187,210,255)).save(f,'PNG')
        data={'method':'NDWI','resolution_m':10,'coverage_pct':90,'bounds':list(sentinel.BOUNDS),'comparisons':[{'period':'2022-2026','land_to_water_ha':1,'water_to_land_ha':2,'net_ha':1}]}
        with patch("backend.accounts.user_from_request", return_value={"id":"test-sig","role":"sig"}), TestClient(app) as c,patch('backend.engine.status',return_value={'ready':True}),patch('backend.sentinel.run',return_value=(data,{'private':object()})),patch('backend.sentinel.thumbnail',return_value=f.getvalue()):
            r=c.post('/api/sentinel/jobs',json={'method':'NDWI'});self.assertEqual(r.status_code,202);ident=r.json()['id']
            try:
                for _ in range(50):
                    status=c.get('/api/sentinel/jobs/'+ident).json()
                    if status['status']=='done':break
                    time.sleep(.02)
                self.assertEqual(status['status'],'done');self.assertNotIn('bundle',status)
                self.assertEqual(c.get(f'/api/sentinel/jobs/{ident}/image/transition/2022-2026.png').status_code,200)
                for ext,prefix in [('png',b'\x89PNG'),('pdf',b'%PDF')]:
                    r=c.get(f'/api/sentinel/jobs/{ident}/map/2022-2026.{ext}');self.assertEqual(r.status_code,200);self.assertTrue(r.content.startswith(prefix))
            finally:s2jobs.pop(ident,None)
    def test_current_landsat_export(self):
        with patch("backend.accounts.user_from_request", return_value={"id":"test-sig","role":"sig"}), TestClient(app) as c:
            r=c.get('/api/map/2000-2026.pdf')
            self.assertEqual(r.status_code,200)
            self.assertTrue(r.content.startswith(b'%PDF'))
            self.assertEqual(c.get('/api/map/1990-2026.pdf').status_code,422)
if __name__=='__main__':unittest.main()
