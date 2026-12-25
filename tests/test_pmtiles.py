import importlib.util
import io
import tempfile
import unittest
from pathlib import Path

@unittest.skipUnless(importlib.util.find_spec("pmtiles") and importlib.util.find_spec("PIL"),
                     "Install the desktop requirements to run the PMTiles integration test.")
class MapPackTests(unittest.TestCase):
    def test_raster_pack_written_with_map_creator_writer(self):
        from pmtiles.writer import Writer
        from pmtiles.tile import TileType, Compression, zxy_to_tileid
        from PIL import Image
        from meshhalla.mapview import Pack
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"test.pmtiles"
            image=Image.new("RGB",(256,256),"#2a535b")
            png=io.BytesIO();image.save(png,format="PNG")
            raw=png.getvalue()
            with path.open("wb") as output:
                writer=Writer(output)
                try:
                    writer.write_tile(zxy_to_tileid(2,1,1),raw)
                    writer.finalize({"tile_type":TileType.PNG,"tile_compression":Compression.NONE,
                                     "min_lon_e7":-90*10**7,"min_lat_e7":1*10**7,
                                     "max_lon_e7":0,"max_lat_e7":66*10**7,
                                     "center_lon_e7":-45*10**7,"center_lat_e7":33*10**7,"center_zoom":2},
                                    {"attribution":"Synthetic test tile"})
                finally:writer.tile_f.close()
            pack=Pack(path)
            try:
                self.assertEqual(pack.reader.get(2,1,1),raw)
                self.assertEqual(pack.min_zoom,2)
                self.assertEqual(pack.attribution,"Synthetic test tile")
                self.assertIsNone(pack.reader.get(2,0,0))
            finally:pack.close()
            with path.open("rb") as f:self.assertEqual(f.read(8),b"PMTiles\x03")
            # Original file is never rewritten, and malformed headers are rejected.
            bad=Path(directory)/"bad.pmtiles";bad.write_bytes(b"NotPMTiles"+bytes(256))
            with self.assertRaises(ValueError):Pack(bad)
