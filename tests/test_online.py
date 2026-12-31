from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.main import app
from backend import online

class OnlineTests(TestCase):
    def test_auth_required_and_browser_available(self):
        with patch.object(online,"ONLINE",True),TestClient(app) as c:
            self.assertEqual(c.get("/").status_code,200)
            self.assertEqual(c.get("/api/status").status_code,200)
            self.assertFalse(c.get("/api/status").json()["ready"])
            self.assertEqual(c.get("/api/health").status_code,200)
            self.assertEqual(c.get("/backend/data/echantillons.geojson").status_code,401)
            self.assertEqual(c.post("/api/jobs",json={"period":"2000-2026"}).status_code,401)
            with patch("backend.accounts.user_from_request",return_value={"id":"test-sig","role":"sig"}),patch("backend.engine.status",return_value={"ready":True,"message":"test"}):
                self.assertEqual(c.get("/api/status").json(),{"ready":True,"message":"Moteur Earth Engine connecté.","hosted":True})
                self.assertEqual(c.get("/backend/data/echantillons.geojson").status_code,404)
            self.assertEqual(c.post("/api/jobs",headers={"Origin":"https://other.example"},json={"period":"2000-2026"}).status_code,403)
    def test_limits(self):
        with patch.object(online,"_buckets",{}),patch.object(online,"_LIMITS",{"jobs":(2,60)}):
            self.assertTrue(online.admit("jobs",0))
            self.assertTrue(online.admit("jobs",1))
            self.assertFalse(online.admit("jobs",2))
            self.assertTrue(online.admit("jobs",61))
