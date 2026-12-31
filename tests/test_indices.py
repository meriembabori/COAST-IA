import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.main import app
from backend.rasters import LAYERS

class TestIndices(unittest.TestCase):
    def test_all_layers(self):
        with patch("backend.accounts.user_from_request", return_value={"id":"test-sig","role":"sig"}), TestClient(app) as c, patch("backend.rasters.create_layer") as create:
            create.side_effect=lambda year,index: {"id":f"test-{year}-{index}","year":year,"index":index,"images":3,**LAYERS[index]}
            for year in (2000,2010,2018,2026):
                for index in ("RGB","NDVI","NDWI","MNDWI"):
                    response=c.get(f"/api/layers/{year}/{index}")
                    self.assertEqual(response.status_code,200)
                    self.assertEqual(response.json()["index"],index)
                    self.assertEqual(response.json()["year"],year)
            self.assertEqual(c.get("/api/layers/2026/ndvi").json()["index"],"NDVI")
            self.assertEqual(c.get("/api/layers/2026/UNKNOWN").status_code,422)
    def test_tiles(self):
        with patch("backend.accounts.user_from_request", return_value={"id":"test-sig","role":"sig"}), TestClient(app) as c, patch("backend.rasters.tile",return_value=b"mock-png") as tile:
            resp=c.get("/api/tiles/id/12/200/300.png")
            self.assertEqual(resp.status_code,200)
            self.assertEqual(resp.headers["content-type"],"image/png")
            tile.assert_called_once_with("id",12,200,300)
