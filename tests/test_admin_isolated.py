"""Offline tests for administration routes; fake GEE/Redis, no credentials."""
import importlib.util
import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient

class AdminTests(unittest.TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ, {"COAST_ADMIN_CODE":"test-only-admin-code-not-real-12345","COAST_ACCESS_CODE":"test-only-access-code"}, clear=False)
        self.env.start()
        module_dir=Path(__file__).resolve().parents[1]/"backend"
        self.pkg="test_admin_package"
        pkg=types.ModuleType(self.pkg);pkg.__path__=[str(module_dir)]
        self.engine=types.SimpleNamespace(status=lambda:{"ready":True})
        self.online=types.SimpleNamespace(ONLINE=False)
        self.store=types.SimpleNamespace(ENABLED=False,PREFIX="test:",ready=lambda:True)
        self.mods=patch.dict(sys.modules,{self.pkg:pkg,self.pkg+".engine":self.engine,self.pkg+".online":self.online,self.pkg+".sharedstore":self.store})
        self.mods.start()
        spec=importlib.util.spec_from_file_location(self.pkg+".admin",module_dir/"admin.py")
        self.admin=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.admin)
        app=FastAPI();app.include_router(self.admin.router);self.client=TestClient(app)
        self.headers={"X-Coast-Admin-Code":os.environ["COAST_ADMIN_CODE"]}
    def tearDown(self):
        self.mods.stop();self.env.stop()
    def test_access_and_toggle(self):
        self.assertEqual(self.client.get("/api/admin/overview").status_code,403)
        self.assertEqual(self.client.post("/api/admin/maintenance",json={"enabled":True}).status_code,403)
        r=self.client.get("/api/admin/overview",headers=self.headers)
        self.assertEqual(r.status_code,200);self.assertTrue(r.json()["gee_ready"]);self.assertEqual(r.headers["cache-control"],"no-store")
        self.assertFalse(r.json()["maintenance"])
        self.assertEqual(self.client.post("/api/admin/maintenance",headers=self.headers,json={"enabled":True}).json(),{"maintenance":True})
        with self.assertRaises(Exception) as e:self.admin.require_available()
        self.assertEqual(e.exception.status_code,503)
        self.client.post("/api/admin/maintenance",headers=self.headers,json={"enabled":False})
        self.admin.require_available()
    def test_missing_admin_secret(self):
        os.environ["COAST_ADMIN_CODE"]=os.environ["COAST_ACCESS_CODE"]
        self.assertEqual(self.client.get("/api/admin/overview",headers=self.headers).status_code,503)
        self.admin.require_available()
    def test_shared_storage(self):
        self.store.ENABLED=True;self.online.ONLINE=True;state={}
        def cmd(op,key,*values):
            if op=="SET":state[key]=values[0];return "OK"
            if op=="GET":return state.get(key)
            if op=="DEL":return int(state.pop(key,None) is not None)
            if op=="EXISTS":return int(key in state)
            raise AssertionError(op)
        self.store.command=cmd
        self.client.post("/api/admin/maintenance",headers=self.headers,json={"enabled":True})
        self.assertTrue(self.client.get("/api/admin/overview",headers=self.headers).json()["maintenance"])
        self.client.post("/api/admin/maintenance",headers=self.headers,json={"enabled":False})
        self.admin.require_available()
if __name__=="__main__":unittest.main()
