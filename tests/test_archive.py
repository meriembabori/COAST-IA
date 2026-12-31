import json,csv,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.main import app
ROOT=Path(__file__).resolve().parents[1]
class TestCoast(unittest.TestCase):
    def test_data(self):
        d=json.loads((ROOT/'dist/data/resultats.json').read_text())
        f=json.loads((ROOT/'dist/data/cartes.geojson').read_text())['features']
        self.assertEqual(len(f),572)
        self.assertEqual(len(d['periods']),4)
        self.assertEqual(len(d['sectors']),16)
        for r in d['periods']:
            self.assertAlmostEqual(r['Accretion_ha']-r['Erosion_ha'],r['Bilan_net_ha'])
            for k in ('Erosion_ha','Accretion_ha'):
                self.assertAlmostEqual(r[k],sum(s[k] for s in d['sectors'] if s['Periode']==r['Periode']))
        self.assertEqual(sum(v['N_eau']+v['N_terre'] for v in d['validation']),399)
        self.assertEqual(sum(v['Matrice'][0][0]+v['Matrice'][1][1] for v in d['validation']),398)
    def test_api(self):
        with patch("backend.accounts.user_from_request", return_value={"id":"test-sig","role":"sig"}), TestClient(app) as c:
            self.assertEqual(c.get('/api/health').status_code,200)
            self.assertFalse(c.get('/api/status').json()['ready'])
            self.assertEqual(c.post('/api/jobs',json={'period':'2000-2026','method':'Random Forest'}).status_code,503)
            self.assertEqual(c.post('/api/jobs',json={'period':'1990-2026'}).status_code,422)
            self.assertEqual(c.get('/data/cartes.geojson').status_code,200)
            self.assertEqual(c.get('/maps/Atlas_COAST_IA.pdf').status_code,200)
            self.assertEqual(c.get('/').status_code,200)
            self.assertEqual(c.get('/backend/data/echantillons.geojson').status_code,404)
if __name__=='__main__':unittest.main()
