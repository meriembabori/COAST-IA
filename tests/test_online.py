import base64
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.main import app
from backend import online

class OnlineTests(TestCase):
    def test_auth_required_and_browser_available(self):
        code="test-code-not-for-production"
        head={"Authorization":"Basic "+base64.b64encode(("coast:"+code).encode()).decode()}
        with patch.object(online,"ONLINE",True),patch.object(online,"CODE",code),TestClient(app) as c:
            self.assertEqual(c.get("/").status_code,401)
            self.assertEqual(c.get("/api/status").status_code,401)
            self.assertEqual(c.get("/api/health").status_code,200)
            self.assertEqual(c.get("/",headers=head).status_code,200)
            self.assertIn("COAST-IA",c.get("/",headers=head).text)
            self.assertEqual(c.get("/backend/data/echantillons.geojson",headers=head).status_code,404)
            with patch("backend.engine.status",return_value={"ready":True,"message":"test"}):
                self.assertEqual(c.get("/api/status",headers=head).json(),{"ready":True,"message":"Moteur Earth Engine connecté.","hosted":True})
            self.assertEqual(c.post("/api/jobs",headers=head|{"Origin":"https://other.example"},json={"period":"2000-2026"}).status_code,403)
    def test_limits(self):
        with patch.object(online,"_buckets",{}),patch.object(online,"_LIMITS",{"jobs":(2,60)}):
            self.assertTrue(online.admit("jobs",0))
            self.assertTrue(online.admit("jobs",1))
            self.assertFalse(online.admit("jobs",2))
            self.assertTrue(online.admit("jobs",61))
