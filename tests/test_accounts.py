"""Run: python -m unittest discover -s tests -p test_accounts.py
Offline application integration; no cloud calls are made."""
import os
import tempfile
import time
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend import main,accounts,sharedstore,online

class AccountsTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"COAST_ACCOUNTS_DB":self.tmp.name+"/accounts.db","COAST_ADMIN_EMAIL":"admin@example.test","COAST_ADMIN_PASSWORD":"not-real-admin-pass-98765"},clear=False);self.env.start()
        self.settings=patch.multiple(sharedstore,ENABLED=False);self.settings.start()
        self.online=patch.object(online,"ONLINE",False);self.online.start()
        self.client=TestClient(main.app)
    def tearDown(self):
        self.online.stop();self.settings.stop();self.env.stop();self.tmp.cleanup()
    def register(self,email="reader@example.test"):
        return self.client.post("/api/auth/register",json={"email":email,"name":"Test Reader","password":"test-only-reader-password","role":"admin"})
    def admin(self):
        c=TestClient(main.app);r=c.post("/api/auth/login",json={"email":"admin@example.test","password":"not-real-admin-pass-98765"})
        self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()["user"]["role"],"admin");return c
    def test_public_and_permissions(self):
        r=self.client.get("/")
        self.assertEqual(r.status_code,200)
        self.assertIn('id="map"',r.text)
        r=self.client.get('/classic.html')
        self.assertIn('id="mapCanvas"',r.text)
        self.assertIn('studio-public-v3',r.text)
        self.assertIn('studio-public-script',r.text)
        self.assertNotIn('www-authenticate',r.headers)
        self.assertEqual(self.client.get("/app",follow_redirects=False).status_code,303)
        with patch.object(main.engine,"status",side_effect=AssertionError("guest called GEE")):
            r=self.client.get("/api/status")
        self.assertEqual(r.status_code,200);self.assertFalse(r.json()["ready"]);self.assertNotIn("www-authenticate",r.headers)
        self.assertEqual(self.client.post("/api/jobs",json={"period":"2000-2026"}).status_code,401)
        self.assertEqual(self.client.get("/api/layers/2026/NDVI").status_code,401)
        self.assertEqual(self.client.get("/data/resultats.json").status_code,200)
        self.assertEqual(self.client.get("/maps/Carte_2000-2026.png").status_code,200)
        self.assertEqual(self.client.get("/api/admin/users").status_code,401)
        self.assertEqual(self.client.post("/api/auth/register",headers={"Origin":"https://wrong.test"},json={}).status_code,403)
        r=self.register();self.assertEqual(r.status_code,201,r.text)
        self.assertEqual(r.json()["user"]["role"],"user");self.assertNotIn("password",r.json()["user"])
        self.assertIn("httponly",r.headers["set-cookie"].lower())
        self.assertEqual(self.client.get("/app").status_code,200)
        self.assertEqual(self.client.get("/api/admin/users").status_code,403)
        self.assertEqual(self.client.post("/api/jobs",json={"period":"2000-2026"}).status_code,403)
        self.assertFalse(self.client.get("/api/status").json()["ready"])
        r=self.client.post("/api/auth/logout");self.assertEqual(r.status_code,200)
        self.assertEqual(self.client.get("/api/auth/me").json(),{"user":None})
    def test_admin_manages_sig_and_ownership(self):
        r=self.register();ident=r.json()["user"]["id"]
        admin=self.admin()
        r=admin.get("/api/admin/users");self.assertEqual(r.status_code,200)
        self.assertEqual(len(r.json()["users"]),2)
        self.assertNotIn("password",r.json()["users"][0])
        self.assertEqual(admin.post("/api/admin/users/"+ident,json={"role":"sig","active":True}).status_code,200)
        self.assertIsNone(self.client.get("/api/auth/me").json()["user"])
        r=self.client.post("/api/auth/login",json={"email":"reader@example.test","password":"test-only-reader-password"})
        self.assertEqual(r.json()["user"]["role"],"sig")
        main.jobs["test-own"]={"status":"done","owner":ident,"result":{"test":True},"created":time.time()}
        main.jobs["test-other"]={"status":"done","owner":"someone_else","result":{"test":True},"created":time.time()}
        try:
            self.assertEqual(self.client.get("/api/jobs/test-own").status_code,200)
            self.assertEqual(self.client.get("/api/jobs/test-other").status_code,404)
            self.assertEqual(admin.get("/api/jobs/test-other").status_code,200)
            self.assertEqual(admin.post("/api/admin/maintenance",json={"enabled":True}).status_code,200)
            self.assertEqual(self.client.post("/api/jobs",json={"period":"2000-2026"}).status_code,503)
            self.assertEqual(admin.post("/api/admin/maintenance",json={"enabled":False}).status_code,200)
            self.assertEqual(admin.post("/api/admin/users/"+ident,json={"role":"sig","active":False}).status_code,200)
            self.assertIsNone(self.client.get("/api/auth/me").json()["user"])
        finally:
            main.jobs.pop("test-own");main.jobs.pop("test-other")
            admin.post("/api/admin/maintenance",json={"enabled":False})
    def test_password_and_persistence(self):
        self.register()
        u=accounts.get("user:"+accounts.uid("reader@example.test"))
        self.assertNotIn("test-only-reader-password",u["password"])
        r=self.client.post("/api/auth/password",json={"current_password":"test-only-reader-password","new_password":"new-test-only-password"})
        self.assertEqual(r.status_code,200,r.text)
        other=TestClient(main.app)
        self.assertEqual(other.post("/api/auth/login",json={"email":"reader@example.test","password":"test-only-reader-password"}).status_code,401)
        self.assertEqual(other.post("/api/auth/login",json={"email":"reader@example.test","password":"new-test-only-password"}).status_code,200)
        self.assertEqual(other.post("/api/auth/register",json={"email":"admin@example.test","name":"Test Name","password":"test-only-strong-password"}).status_code,409)
    def test_redis_account_storage(self):
        # Simulates the Upstash command contract for persistent records and session TTL.
        state={};calls=[]
        def command(op,key,*args):
            calls.append((op,key,args))
            if op=="SET":
                if "NX" in args and key in state:return None
                state[key]=args[0];return "OK"
            if op=="GET":return state.get(key)
            if op=="DEL":return int(state.pop(key,None) is not None)
            raise AssertionError(op)
        with patch.object(sharedstore,"ENABLED",True),patch.object(sharedstore,"command",side_effect=command):
            self.assertTrue(accounts.put("user:test",{"id":"test"},nx=True))
            self.assertFalse(accounts.put("user:test",{"id":"different"},nx=True))
            self.assertEqual(accounts.get("user:test"),{"id":"test"})
            accounts.put("session:test",{"uid":"test"},ttl=accounts.SESSION_TTL)
            self.assertIn("EX",calls[-1][2])
            self.assertNotIn("EX",calls[0][2])
            accounts.delete("session:test");self.assertIsNone(accounts.get("session:test"))
if __name__=="__main__":unittest.main()
