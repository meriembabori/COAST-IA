from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.main import app
from backend import online,sharedstore

class OnlineTests(TestCase):
    def test_public_access_without_basic_auth(self):
        with patch.object(online,"ONLINE",True),patch.object(sharedstore,"ENABLED",False),patch.object(online,"_buckets",{}),TestClient(app) as c:
            r=c.get("/")
            self.assertEqual(r.status_code,200)
            self.assertNotIn("www-authenticate",r.headers)
            self.assertIn("COAST-IA",r.text)
            self.assertNotIn('MAQUETTE INTERACTIVE · MODE HYBRIDE',r.text)
            self.assertNotIn('id="apiUrl"',r.text)
            self.assertNotIn('id="copyGeeCommands"',r.text)
            self.assertIn('id="testConnect"',r.text)
            self.assertEqual(c.get("/api/health").status_code,200)
            self.assertEqual(c.get("/backend/data/echantillons.geojson").status_code,404)
            with patch("backend.engine.status",return_value={"ready":True,"message":"test"}):
                status=c.get("/api/status")
                self.assertEqual(status.json(),{"ready":True,"message":"Moteur Earth Engine connecté.","hosted":True})
                self.assertNotIn("www-authenticate",status.headers)
            self.assertEqual(c.post("/api/jobs",headers={"Origin":"https://other.example"},json={"period":"2000-2026"}).status_code,403)
            self.assertEqual(c.post("/api/jobs",json={"period":"1999-2026"}).status_code,422)
    def test_limits(self):
        with patch.object(online,"_buckets",{}),patch.object(online,"_LIMITS",{"jobs":(2,60)}):
            self.assertTrue(online.admit("jobs",0))
            self.assertTrue(online.admit("jobs",1))
            self.assertFalse(online.admit("jobs",2))
            self.assertTrue(online.admit("jobs",61))
    def test_cloud_limit_public_and_archives_still_available(self):
        with patch.object(online,"ONLINE",True),patch.object(sharedstore,"ENABLED",False),patch.object(online,"_buckets",{}),patch.object(online,"_LIMITS",{"status":(1,60)}),TestClient(app) as c:
            with patch("backend.engine.status",return_value={"ready":True}):
                self.assertEqual(c.get("/api/status").status_code,200)
            self.assertEqual(c.get("/api/status").status_code,429)
            self.assertEqual(c.get("/").status_code,200)
