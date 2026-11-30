"""Validate the shipped NVIDIA catalog and its database/search identities offline."""
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import collector
import database
from test_collector import H100_TABLE, H200_TABLE, table


class ShippedCatalogTests(unittest.TestCase):
    def setUp(self):
        self.rows, warnings = collector.load_nvidia_catalog()
        self.assertEqual(warnings, [])
        self.assertTrue(self.rows)

    def test_normalization_series_year_and_required_variants(self):
        keys = set()
        for row in self.rows:
            with self.subTest(model=row["model"]):
                key = row["product_id"]
                self.assertNotIn(key, keys)
                keys.add(key)
                stored = database._normalize("GPU", row)
                self.assertEqual(stored["product_id"], key)
                self.assertIn(row["form_factor"], {"Desktop", "Workstation", "Data Center"})
                name = stored["model"].removeprefix("NVIDIA ")
                series = database._series(name, "NVIDIA")
                if series:
                    self.assertEqual(row["series"], series)
                year = row["release_year"]
                self.assertTrue(year is None or 2006 <= year <= date.today().year)
        required = {
            "nvidia-geforce-8800-gt-512mb-gddr3", "nvidia-geforce-8800-gt-1gb-gddr3",
            "nvidia-geforce-gtx-260-896mb-gddr3", "nvidia-geforce-gtx-580-1536mb-gddr5",
            "nvidia-quadro-fx-5800-4gb-gddr3", "nvidia-tesla-c1060-4gb-gddr3",
            "nvidia-tesla-v100-sxm2-16gb-hbm2", "nvidia-a100-sxm4-80gb-hbm2e",
        }
        self.assertEqual(required - keys, set())

    def test_all_four_hopper_variants_merge_with_online_specs(self):
        types = {(collector._model_name(r["model"]), r["vram_mb"]): r["vram_type"]
                 for r in self.rows if r["form_factor"] == "Data Center"}
        live = []
        for sample, url in zip((H100_TABLE, H200_TABLE), collector.NVIDIA_DATACENTER_URLS):
            rows, skipped = collector.parse_nvidia_datacenter([table(sample)], url, types)
            self.assertEqual(skipped, [])
            live.extend(rows)
        merged = collector.merge_nvidia(live, self.rows)
        self.assertEqual(len(merged), len(self.rows))
        hopper = {r["product_id"]: r for r in merged if r["series"] == "H Series"}
        expected = ["nvidia-h100-sxm-80gb-hbm3", "nvidia-h100-nvl-94gb-hbm3",
                    "nvidia-h200-sxm-141gb-hbm3e", "nvidia-h200-nvl-141gb-hbm3e"]
        self.assertEqual(len(live), 4)
        for index, key in enumerate(expected):
            self.assertEqual(hopper[key]["source_url"], collector.NVIDIA_DATACENTER_URLS[index // 2])
        self.assertEqual((hopper[expected[0]]["bandwidth_gbps"], hopper[expected[0]]["tdp_w"]), (3350, 700))

    def test_database_search_and_display_fields(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(database, "DB_PATH", Path(folder) / "gpu.db"):
            database.save_gpus(self.rows, brand="nvidia")
            for term in ("8800", "tesla", "v100", "gddr3", "512mb", "896mb", "hbm3e"):
                with self.subTest(term=term):
                    self.assertTrue(database.search_hardware(term))
            by_key = {r["product_id"]: r for form in ("Desktop", "Workstation", "Data Center")
                      for r in database.get_gpus(form)}
            self.assertEqual(len(by_key), len(self.rows))
            gt = by_key["nvidia-geforce-8800-gt-512mb-gddr3"]
            self.assertEqual((gt["form_factor"], gt["series"]), ("Desktop", "GeForce 8 Series"))
            self.assertEqual((gt["vram_mb"], gt["vram_gb"], gt["vram_type"], gt["bus_bits"]),
                             (512, None, "GDDR3", 256))
            self.assertIsNone(by_key["nvidia-tesla-v100-sxm2-16gb-hbm2"]["bus_bits"])
            k80 = by_key["nvidia-tesla-k80-24gb-gddr5"]
            self.assertEqual((k80["vram_gb"], k80["bus_bits"]), (24, 384))


if __name__ == "__main__":
    unittest.main()
