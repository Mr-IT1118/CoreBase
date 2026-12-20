"""Offline regression tests. Run: py -m unittest -v test_collector.py"""

import copy
import io
import json
import sys
import tempfile
import types
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import collector
import database


# Relevant fields from AMD's actual data-json attribute, observed 2026-11-24 UTC.
# Not used as a fallback by the collector; these are test samples only.
AMD_SAMPLE = json.loads(r'''{"items":[
{"elements":{"name":{"formatValue":"Radeon\u2122 630"},"boardType":{"formatValue":["Desktop","Notebook"],"separator":" , "},"maxMemorySize":{"formatValue":"4","suffix":" GB"},"memoryType":{"formatValue":["GDDR5"],"separator":" / "},"memoryInterface":{"formatValue":"64-bit"}}},
{"elements":{"name":{"formatValue":"Radeon\u2122 RX 580"},"boardType":{"formatValue":["Component"],"separator":" , "},"maxMemorySize":{"formatValue":"8","suffix":" GB"},"memoryType":{"formatValue":["GDDR5"],"separator":" / "},"memoryInterface":{"formatValue":"256-bit"}}},
{"elements":{"name":{"formatValue":"Radeon\u2122 520"},"boardType":{"formatValue":["Desktop","Notebook"],"separator":" , "},"maxMemorySize":{"formatValue":"4","suffix":" GB"},"memoryType":{"formatValue":["GDDR5"],"separator":" / "},"memoryInterface":{"formatValue":"64-bit"}}},
{"elements":{"name":{"formatValue":"AMD Radeon\u2122 RX 7900 XTX"},"boardType":{"formatValue":["Component"],"separator":" , "},"maxMemorySize":{"formatValue":"24","suffix":" GB"},"memoryType":{"formatValue":["GDDR6"],"separator":" / "},"memoryInterface":{}}},
{"elements":{"name":{"formatValue":"AMD Radeon\u2122 RX 9070 XT"},"boardType":{"formatValue":["Desktop"],"separator":" , "},"maxMemorySize":{"formatValue":"16","suffix":" GB"},"memoryType":{"formatValue":["GDDR6"],"separator":" / "},"memoryInterface":{"formatValue":"256-bit"}}},
{"elements":{"name":{"formatValue":"Radeon\u2122 RX Vega 64"},"boardType":{"formatValue":["Desktop","Component"],"separator":" , "},"maxMemorySize":{"formatValue":"8","suffix":" GB"},"memoryType":{"formatValue":["HBM2"],"separator":" / "},"memoryInterface":{"formatValue":"2048-bit"}}}
]}''')


def table(rows):
    return [[{"text": text, "link": None} for text in row] for row in rows]


# Selected product table cells, observed 2026-11-29 UTC. Test samples only.
# Neither NVIDIA product table supplied the memory type on that date.
H100_TABLE = [
    ["", "H100 SXM", "H100 NVL"],
    ["GPU Memory", "80GB", "94GB"],
    ["GPU Memory Bandwidth", "3.35TB/s", "3.9TB/s"],
    ["Max Thermal Design Power (TDP)", "Up to 700W (configurable)", "350-400W (configurable)"],
    ["Interconnect", "NVIDIA NVLink™: 900GB/s PCIe Gen5: 128GB/s",
     "NVIDIA NVLink: 600GB/s PCIe Gen5: 128GB/s"],
]
H200_TABLE = [
    ["", "H200 SXM¹", "H200 NVL¹"],
    ["GPU Memory", "141GB", "141GB"],
    ["GPU Memory Bandwidth", "4.8TB/s", "4.8TB/s"],
    ["Max Thermal Design Power (TDP)", "Up to 700W (configurable)", "Up to 600W (configurable)"],
]


class DataCenterTests(unittest.TestCase):
    def parse(self, rows, index=0):
        return collector.parse_nvidia_datacenter([table(rows)], collector.NVIDIA_DATACENTER_URLS[index])

    def test_supported_variants_and_unknown_specs(self):
        h100 = [*H100_TABLE, ["Memory Type", "HBM3", "HBM3"]]
        h200 = [H200_TABLE[0], ["GPU Memory", "141GB HBM3e", "141GB HBM3e"], *H200_TABLE[2:]]
        first, warnings = self.parse(h100)
        second, other_warnings = self.parse(h200, 1)
        self.assertEqual(warnings + other_warnings, [])
        rows = first + second
        self.assertEqual([r["product_id"] for r in rows], [
            "nvidia-nvidia-h100-sxm-80gb-hbm3", "nvidia-nvidia-h100-nvl-94gb-hbm3",
            "nvidia-nvidia-h200-sxm-141gb-hbm3e", "nvidia-nvidia-h200-nvl-141gb-hbm3e",
        ])
        self.assertEqual(first[0]["model"], "NVIDIA H100 SXM [80 GB HBM3]")
        self.assertEqual(first[0]["pcie_interface"], "PCIe Gen 5")
        self.assertEqual([r["bandwidth_gbps"] for r in rows], [3350, 3900, 4800, 4800])
        self.assertEqual([r["tdp_w"] for r in rows], [700, None, 700, 600])
        for i, row in enumerate(rows):
            self.assertEqual((row["series"], row["form_factor"], row["source_url"]),
                             ("H Series", "Data Center", collector.NVIDIA_DATACENTER_URLS[i // 2]))
            for field in ("bus_bits", "compute_units", "architecture", "base_clock_mhz", "release_year"):
                self.assertIsNone(row[field])
        with tempfile.TemporaryDirectory() as folder, patch.object(database, "DB_PATH", Path(folder) / "gpu.db"):
            database.save_gpus(rows, brand="nvidia")
            before = database.get_gpus("Data Center")
            self.assertEqual(len(before), 4)
            self.assertEqual({row["series"] for row in before}, {"H Series"})
            self.assertEqual(before[1]["product_id"], "nvidia-h100-sxm-80gb-hbm3")
            self.assertEqual(database.get_gpus(), [])
            for term, count in (("h100", 2), ("hbm3e", 2), ("80gb", 1)):
                self.assertEqual(len(database.search_hardware(term)), count)
            # Make the old update time deterministic even on a coarse system clock.
            with closing(database.connect()) as db, db:
                db.execute("UPDATE gpus SET updated_at='2000-01-01T00:00:00.000Z'")
            database.save_gpus(rows, brand="nvidia")
            after = database.get_gpus("Data Center")
            self.assertEqual([r["created_at"] for r in before], [r["created_at"] for r in after])
            self.assertTrue(all(r["updated_at"] >= r["created_at"] for r in after))

    def test_incomplete_and_misaligned_tables(self):
        for rows in (H100_TABLE, H200_TABLE):
            with self.assertRaisesRegex(ValueError, "Ambiguous memory type"):
                self.parse(rows)
        rows, warnings = self.parse([*H100_TABLE, ["Memory Type", "", "HBM3"]])
        self.assertEqual(len(rows), 1)
        self.assertIn("H100 SXM: Ambiguous memory type", warnings[0])
        for rows, reason in (([["", "GeForce RTX 3080"]], "header not found"),
                             ([H100_TABLE[0]], "missing GPU Memory"),
                             ([H100_TABLE[0], ["GPU Memory", "94GB HBM3"]], "alignment")):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.parse(rows)
        rows, _ = self.parse([["", "NVIDIA H100 NVL"], ["GPU Memory", "94 GB HBM3"],
                              ["Memory Bus", "6,016 bits"], ["CUDA Cores", "1,024"]])
        self.assertEqual((rows[0]["bus_bits"], rows[0]["compute_units"]), (6016, 1024))
        self.assertIsNone(rows[0]["bandwidth_gbps"])
        self.assertIsNone(rows[0]["tdp_w"])
        with self.assertRaisesRegex(ValueError, "memory interface"):
            collector.records("nvidia", "GeForce", "8 GB GDDR6", "", collector.NVIDIA_URL)

    def test_units(self):
        for text, value in (("3.35 TB/s", 3350), ("3,350 GB/s", 3350), ("4.8TB/sec", 4800),
                            ("101TB/s", None), ("320 Gb/s", None)):
            self.assertEqual(collector.parse_bandwidth_gbps(text), value)
        for kind in ("HBM2", "HBM2e", "HBM3", "HBM3e"):
            self.assertEqual(collector.memory_variants("141GB " + kind), [(141 * 1024, kind.upper())])


class NvidiaCatalogUnitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "catalog.json"
        location = patch.object(collector, "CATALOG_PATH", self.path)
        location.start()
        self.addCleanup(location.stop)
        self.desktop = dict(model="GeForce 8800 GT", series="GeForce 8 Series", form_factor="Desktop",
                            memory="512 MB GDDR3", bus="256-bit", source_url="https://example.org/8800")
        self.compute = dict(model="H100 SXM", series="H Series", form_factor="Data Center",
                            memory="80 GB HBM3", source_url="https://example.org/h100")

    def load(self, entries):
        self.path.write_text(json.dumps(entries), encoding="utf-8")
        return collector.load_nvidia_catalog()

    def test_capacity_and_record_identity(self):
        for memory, size, kind in (("512 MB GDDR3", 512, "GDDR3"), ("896 MB GDDR3", 896, "GDDR3"),
                                   ("1.5 GB GDDR5", 1536, "GDDR5")):
            with self.subTest(memory=memory):
                self.assertEqual(collector.memory_variants(memory), [(size, kind)])
        for memory in ("1.3 GB GDDR5", "0 MB GDDR3", "2048 GB HBM3"):
            with self.subTest(memory=memory), self.assertRaisesRegex(ValueError, "Invalid memory capacity"):
                collector.memory_variants(memory)
        for memory, suffix, gb in (("512 MB GDDR3", "512mb-gddr3", None), ("8 GB GDDR6", "8gb-gddr6", 8)):
            row, = collector.records("nvidia", "Example", memory, "256-bit", collector.NVIDIA_URL)
            self.assertEqual(row["product_id"], "nvidia-nvidia-example-" + suffix)
            self.assertEqual(row["model"], f"NVIDIA Example [{memory}]")
            self.assertEqual(row["vram_gb"], gb)

    def test_missing_malformed_and_non_array(self):
        for content in (None, "[", "{}"):
            with self.subTest(content=content):
                if content is not None:
                    self.path.write_text(content, encoding="utf-8")
                rows, skipped = collector.load_nvidia_catalog()
                self.assertEqual(rows, [])
                warning, = skipped
                self.assertTrue(warning.startswith("catalog: "))
                if content is None:
                    self.assertIn(self.path.name, warning)
                if content == "{}":
                    self.assertIn("expected an array", warning)

    def test_bad_entry_skips_only_that_variant(self):
        for change, reason in (({"memory": None}, "missing or invalid memory"),
                               ({"source_url": None}, "missing or invalid source_url"),
                               ({"bus": None}, "Missing or ambiguous memory interface"),
                               ({"source_url": "http://example.org"}, "expected HTTPS source_url"),
                               ({"tdp_w": "105W"}, "invalid tdp_w"),
                               ({"form_factor": "Mobile"}, "invalid form_factor"),
                               ({"memory": "512 MB / 1 GB GDDR3"}, "expected one memory variant")):
            with self.subTest(change=change):
                rows, skipped = self.load([{**self.desktop, **change}, self.compute])
                valid, = rows
                self.assertIsNone(valid["bus_bits"])
                self.assertIsNone(valid["base_clock_mhz"])
                warning, = skipped
                self.assertIn("catalog: GeForce 8800 GT: " + reason, warning)
        with self.assertRaisesRegex(ValueError, "Duplicate catalog product ID"):
            self.load([self.desktop, self.desktop])
        with self.assertRaisesRegex(ValueError, "Duplicate catalog product ID"):
            self.load([dict(self.compute, model="A100", memory="80 GB HBM2E"),
                       dict(self.compute, model="A100 80GB", memory="80 GB HBM2E")])

    def test_capacity_mismatch_keeps_catalog_variant(self):
        rows, skipped = self.load([self.compute, dict(self.compute, model="H100 NVL", memory="96 GB HBM3")])
        self.assertEqual(skipped, [])
        types = {("h100 sxm", 80 * 1024): "HBM3", ("h100 nvl", 96 * 1024): "HBM3"}
        online, warnings = collector.parse_nvidia_datacenter([table(H100_TABLE)], collector.NVIDIA_DATACENTER_URLS[0], types)
        self.assertEqual(len(online), 1)
        warning, = warnings
        self.assertIn("H100 NVL: Catalog capacity mismatch", warning)
        self.assertCountEqual([r["vram_gb"] for r in collector.merge_nvidia(online, rows)], [80, 96])

    def test_explicit_page_type_supersedes_catalog_type(self):
        rows, _ = self.load([dict(self.compute, memory="80 GB HBM3E")])
        online, skipped = collector.parse_nvidia_datacenter(
            [table([*H100_TABLE, ["Memory Type", "HBM3", "HBM3"]])],
            collector.NVIDIA_DATACENTER_URLS[0], {("h100 sxm", 80 * 1024): "HBM3E"})
        self.assertEqual(skipped, ["H100 SXM: catalog conflict: HBM3E vs page HBM3"])
        self.assertEqual(collector.merge_nvidia(online, rows), online)

    def test_merge_priority_and_conflicts(self):
        catalog, _ = self.load([self.desktop, dict(self.compute, architecture="Hopper", tdp_w=600)])
        old_card, compute = catalog
        live = dict(compute, source_url=collector.NVIDIA_DATACENTER_URLS[0], tdp_w=700,
                    architecture=None, form_factor=None, series="Other")
        other, = collector.records("nvidia", "GeForce RTX 3070", "8 GB GDDR6", "256-bit", collector.NVIDIA_URL)
        combined = collector.merge_nvidia([live, other], catalog)
        self.assertCountEqual(combined, [old_card, dict(compute, source_url=live["source_url"], tdp_w=700), other])
        with self.assertRaisesRegex(ValueError, "Conflicting product ID"):
            collector.merge_nvidia([other, dict(other, bus_bits=128)], catalog)
        with self.assertRaisesRegex(ValueError, "Conflicting product ID"):
            collector.merge_nvidia([live, dict(live, architecture="Hopper")], catalog)
        # A merge error must reach the synchronization boundary, even with a usable local catalog.
        with patch.object(collector, "navigate"), patch.object(collector, "wait_for_tables"), \
             patch.object(collector, "parse_nvidia", return_value=([other, dict(other, bus_bits=128)], [])), \
             patch.object(collector, "parse_nvidia_datacenter", return_value=([], [])), \
             self.assertRaisesRegex(ValueError, "Conflicting product ID"):
            collector.collect_nvidia(Mock())


class AmdTests(unittest.TestCase):
    def test_official_samples_and_missing_specs(self):
        rows, skipped = collector.parse_amd_payload(AMD_SAMPLE, 6)
        actual = {row["model"]: (row["vram_gb"], row["bus_bits"]) for row in rows}
        self.assertEqual(actual, {
            "Radeon RX 580 [8 GB GDDR5]": (8, 256),
            "AMD Radeon RX 9070 XT [16 GB GDDR6]": (16, 256),
            "Radeon RX Vega 64 [8 GB HBM2]": (8, 2048),
        })
        self.assertEqual(len(skipped), 3)
        self.assertTrue(any("7900 XTX" in warning for warning in skipped))
        self.assertTrue(all(row["source_url"] == collector.AMD_URL for row in rows))

    def test_first_display_page_cannot_be_mistaken_for_full_dataset(self):
        with self.assertRaisesRegex(ValueError, "page reports 204"):
            collector.parse_amd_payload(AMD_SAMPLE, expected_total=204)

    def test_changed_schema_and_empty_dataset_fail(self):
        for payload in ({}, {"items": []}, {"items": [{"elements": {}}]}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                collector.parse_amd_payload(payload)

    def test_duplicate_product_fails(self):
        payload = copy.deepcopy(AMD_SAMPLE)
        payload["items"].append(payload["items"][4])
        with self.assertRaisesRegex(ValueError, "repeated a product"):
            collector.parse_amd_payload(payload)

    def test_ambiguous_memory_types_are_not_assigned_same_max_capacity(self):
        payload = copy.deepcopy(AMD_SAMPLE)
        payload["items"][4]["elements"]["memoryType"]["formatValue"] = ["DDR3", "GDDR5"]
        rows, skipped = collector.parse_amd_payload(payload)
        self.assertFalse(any("9070" in row["model"] for row in rows))
        self.assertTrue(any("9070" in warning and "ambiguous" in warning for warning in skipped))

    def test_explicit_units_are_preserved(self):
        self.assertEqual(collector.amd_field_values({"formatValue": "16", "suffix": " GB"}), ["16 GB"])
        self.assertEqual(collector.amd_field_values({"formatValue": "16 GB", "suffix": " GB"}), ["16 GB"])
        self.assertEqual(collector.amd_field_values({"value": "256_bit"}), [])

    def test_counter_accepts_early_load_but_rejects_filters(self):
        self.assertIsNone(collector.amd_expected_total(""))
        self.assertEqual(collector.amd_expected_total("Showing 1 to 25 of 204 entries"), 204)
        self.assertEqual(collector.amd_expected_total("Showing 1 to 50 of 1,204 entries"), 1204)
        with self.assertRaises(ValueError):
            collector.amd_expected_total("Showing 1 to 25 of 60 entries (filtered from 204 total entries)")

    def test_collection_uses_embedded_data_without_next_button(self):
        page = Mock(spec=["wait_for_function", "evaluate"])
        page.evaluate.return_value = {"payload": AMD_SAMPLE, "summary": "Showing 1 to 6 of 6 entries"}
        with patch.object(collector, "navigate"):
            rows, _ = collector.collect_amd(page)
        self.assertEqual(len(rows), 3)
        self.assertEqual(page.evaluate.call_args.args[0], collector.AMD_DATA_JS)


class ExistingVendorTests(unittest.TestCase):
    def test_catalog_fallback_is_reported_as_partial(self):
        for brand, model in (("amd", "Radeon RX 5500 XT"), ("intel", "Arc B580")):
            with self.subTest(brand=brand), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                entry = {"model": model, "series": "Example", "form_factor": "Desktop",
                         "memory": "8 GB GDDR6", "bus": "128-bit", "source_url": f"https://www.{brand}.com/"}
                (root / f"{brand}_catalog.json").write_text(json.dumps([entry]), encoding="utf-8")
                with patch.dict(sys.modules, {"playwright.sync_api": MagicMock()}), \
                     patch.object(collector, "__file__", str(root / "collector.py")), \
                     patch.object(collector, "collect_" + brand, side_effect=RuntimeError("offline")), \
                     self.assertLogs(collector.LOG, level="WARNING"), redirect_stdout(io.StringIO()):
                    report = {}
                    rows = collector.collect_gpus([brand], report=report)
                self.assertEqual(len(rows), 1)
                details = report["brands"][brand]
                self.assertEqual(details["status"], "partial")
                self.assertEqual(details["skipped"], [f"{brand}: RuntimeError: offline"])

    def test_arc_pro_workstation_model_number(self):
        for number in ("A60", "Pro A60"):
            with self.subTest(number=number):
                rows = collector.parse_intel([table([
                    ["Vertical Segment", "Workstation"], ["Model Number", number],
                    ["Memory", "12 GB GDDR6"], ["Graphics Memory Interface", "192 bit"],
                ])], "https://www.intel.com/products/sku/123/graphics/specifications.html")
                self.assertEqual(rows[0]["model"], "Intel Arc Pro A60 [12 GB GDDR6]")
                self.assertEqual(rows[0]["form_factor"], "Workstation")

    def test_catalog_merge_uses_variant_identity_and_preserves_unmatched_sku(self):
        url = "https://www.intel.com/"
        row, = collector.records("intel", "Intel Arc A770", "16 GB GDDR6", "256-bit", url,
                                 identity="sku-123", specs={"tdp_w": 225})
        other, = collector.records("intel", "Intel Arc A770", "8 GB GDDR6", "256-bit", url,
                                   identity="sku-456")
        key = database._normalize("GPU", row)["product_id"]
        catalog = dict(row, product_id=key, model="Arc A770 [16 GB GDDR6]", tdp_w=200,
                       release_year=2022, series="Arc A-Series", form_factor="Desktop")
        result = collector.merge_gpu_catalog("intel", [dict(row, series="Other"), other], [catalog])
        self.assertEqual(result, [dict(catalog, tdp_w=225), other])
        with self.assertRaisesRegex(ValueError, "Conflicting product ID"):
            collector.merge_gpu_catalog("intel", [row, dict(row, tdp_w=250)], [catalog])

    def test_nvidia_capacity_width_pairing(self):
        rows, _ = collector.parse_nvidia([table([
            ["", "GeForce RTX 3080", "GeForce RTX 5060 Ti"],
            ["Standard Memory Config", "12 GB GDDR6X / 10 GB GDDR6X", "16 GB / 8 GB GDDR7"],
            ["Memory Interface Width", "384-bit / 320-bit", "128-bit"],
        ])])
        self.assertEqual([(r["vram_gb"], r["bus_bits"]) for r in rows], [(12, 384), (10, 320), (16, 128), (8, 128)])
        self.assertEqual(len({r["product_id"] for r in rows}), 4)

    def test_intel_separate_and_combined_memory_fields(self):
        for model, sku, fields, size, width in [
            ("A770", "229151", [["Memory Size", "16 GB"], ["Memory Type", "GDDR6"]], 16, 256),
            ("B580", "241598", [["Memory", "12 GB GDDR6"]], 12, 192),
        ]:
            with self.subTest(model=model):
                rows = collector.parse_intel([table([
                    ["Vertical Segment", "Desktop"], ["Model Number", model],
                    ["Graphics Memory Interface", f"{width} bit"], *fields,
                ])], f"https://www.intel.com/content/www/us/en/products/sku/{sku}/gpu/specifications.html")
                self.assertEqual((rows[0]["vram_gb"], rows[0]["bus_bits"]), (size, width))

    def test_nvidia_extended_specs_and_variants(self):
        rows, _ = collector.parse_nvidia([
            table([
                ["", "GeForce RTX 5090", "GeForce RTX 4090"],
                ["NVIDIA CUDA \u00ae Cores", "21760", "16384"],
                ["Shader Cores", "Blackwell", "Ada Lovelace 83 TFLOPS"],
                ["Boost Clock (GHz)", "2.41", "2.52"],
                ["Base Clock (GHz)", "2.01", "2.23"],
                ["Standard Memory Config", "32 GB GDDR7", "24 GB GDDR6X"],
                ["Memory Interface Width", "512-bit", "384-bit"],
                ["Memory Bandwidth", "1792 GB/sec", "1008 GB/sec"],
                ["PCI Express", "Gen 5", "Gen 4"],
                ["Total Graphics Power (W)", "575", "450"],
                ["Required System Power (W) (5)", "1000", "850"],
            ]),
            table([
                ["", "GeForce RTX 3080", "GeForce GTX 1660 Ti"],
                ["NVIDIA CUDA \u00ae Cores", "8960 / 8704", "1536"],
                ["Boost Clock (MHz)", "1710", "1770"],
                ["Base Clock (MHz)", "1260 / 1440", "1500"],
                ["Standard Memory Config", "12 GB GDDR6X / 10 GB GDDR6X", "6GB GDDR6"],
                ["Memory Interface Width", "384-bit / 320-bit", "192-bit"],
                ["NVIDIA Architecture Name", "Ampere", "Turing"],
                ["PCI Express Gen 4", "Yes", "-"],
                ["Graphics Card Power (W)", "350 / 320", "120"],
                ["Minimum System Power (W) (3)", "750", "450"],
            ]),
        ])
        by_id = {r["product_id"]: r for r in rows}
        rtx5090 = by_id["nvidia-nvidia-geforce-rtx-5090-32gb-gddr7"]
        self.assertEqual(rtx5090["architecture"], "Blackwell")
        self.assertEqual(rtx5090["compute_units"], 21760)
        self.assertEqual(rtx5090["compute_unit_type"], "CUDA Cores")
        self.assertEqual((rtx5090["base_clock_mhz"], rtx5090["boost_clock_mhz"]), (2010, 2410))
        self.assertEqual((rtx5090["tdp_w"], rtx5090["recommended_psu_w"]), (575, 1000))
        self.assertEqual((rtx5090["bandwidth_gbps"], rtx5090["pcie_interface"]), (1792.0, "PCIe Gen 5"))

        self.assertEqual(by_id["nvidia-nvidia-geforce-rtx-4090-24gb-gddr6x"]["architecture"], "Ada Lovelace")

        rtx3080_12 = by_id["nvidia-nvidia-geforce-rtx-3080-12gb-gddr6x"]
        rtx3080_10 = by_id["nvidia-nvidia-geforce-rtx-3080-10gb-gddr6x"]
        self.assertEqual((rtx3080_12["compute_units"], rtx3080_12["base_clock_mhz"], rtx3080_12["tdp_w"]), (8960, 1260, 350))
        self.assertEqual((rtx3080_10["compute_units"], rtx3080_10["base_clock_mhz"], rtx3080_10["tdp_w"]), (8704, 1440, 320))
        self.assertEqual(rtx3080_12["pcie_interface"], "PCIe Gen 4")

        gtx1660ti = by_id["nvidia-nvidia-geforce-gtx-1660-ti-6gb-gddr6"]
        self.assertEqual((gtx1660ti["architecture"], gtx1660ti["boost_clock_mhz"], gtx1660ti["tdp_w"]), ("Turing", 1770, 120))

    def test_amd_extended_specs_and_ambiguous_ranges(self):
        payload = {"items": [
            {"elements": {
                "name": {"formatValue": "AMD Radeon\u2122 RX 9070 XT"},
                "boardType": {"formatValue": ["Desktop"]},
                "maxMemorySize": {"formatValue": "16", "suffix": " GB"},
                "memoryType": {"formatValue": ["GDDR6"]},
                "memoryInterface": {"formatValue": "256-bit"},
                "streamProcessors": {"formatValue": ["4096"]},
                "gameFrequency": {"formatValue": "2400 MHz"},
                "boostFrequency": {"formatValue": ["2970 MHz"]},
                "memoryBandwidth": {"formatValue": "640", "suffix": " GB/s"},
                "typicalBoardPowerDesktop": {"formatValue": "304W"},
                "minimumPsuRecommendation": {"formatValue": "750", "suffix": "W"},
                "busType": {"formatValue": ["PCIe\u00ae 5.0 x16"]},
                "launchDate": {"formatValue": "Q1 2025"},
            }},
            {"elements": {
                "name": {"formatValue": "Radeon\u2122 RX 560"},
                "boardType": {"formatValue": ["Desktop"]},
                "maxMemorySize": {"formatValue": "4", "suffix": " GB"},
                "memoryType": {"formatValue": ["GDDR5"]},
                "memoryInterface": {"formatValue": "128-bit"},
                "streamProcessors": {"formatValue": ["896", "1024"]},
                "baseFrequency": {"formatValue": ["1175 MHz"]},
                "boostFrequency": {"formatValue": ["1275 MHz"]},
                "typicalBoardPowerDesktop": {"formatValue": "60-80 W"},
                "supportedTechnologies": {"formatValue": ["4th Gen GCN Architecture", "AMD FreeSync\u2122 Technology"]},
            }},
        ]}
        rows, _ = collector.parse_amd_payload(payload, 2)
        rx9070 = rows[0]
        self.assertEqual(rx9070["compute_units"], 4096)
        self.assertEqual(rx9070["compute_unit_type"], "Stream Processors")
        self.assertEqual((rx9070["base_clock_mhz"], rx9070["boost_clock_mhz"]), (2400, 2970))
        self.assertEqual((rx9070["tdp_w"], rx9070["recommended_psu_w"]), (304, 750))
        self.assertEqual((rx9070["bandwidth_gbps"], rx9070["pcie_interface"], rx9070["release_year"]), (640.0, "PCIe 5.0 x16", 2025))

        rx560 = rows[1]
        self.assertIsNone(rx560["compute_units"])
        self.assertIsNone(rx560["tdp_w"])
        self.assertEqual(rx560["architecture"], "4th Gen GCN")

    def test_intel_extended_specs(self):
        rows = collector.parse_intel([table([
            ["Vertical Segment", "Desktop"],
            ["Model Number", "B580"],
            ["Microarchitecture", "Xe2"],
            ["Launch Date", "Q4'24"],
            ["Xe-cores", "20"],
            ["Graphics Clock", "2670 MHz"],
            ["TBP", "190 W"],
            ["Minimum Power Supply Unit", "600 W"],
            ["Memory", "12 GB GDDR6"],
            ["Graphics Memory Interface", "192 bit"],
            ["Graphics Memory Bandwidth", "456 GB/s"],
            ["PCI Express Configurations", "PCI Express 4.0 x8"],
        ])], "https://www.intel.com/content/www/us/en/products/sku/241598/intel-arc-b580-graphics/specifications.html")
        b580 = rows[0]
        self.assertEqual(b580["architecture"], "Xe2")
        self.assertEqual((b580["compute_units"], b580["compute_unit_type"]), (20, "Xe-Cores"))
        self.assertEqual((b580["base_clock_mhz"], b580["tdp_w"], b580["release_year"]), (2670, 190, 2024))
        self.assertEqual(b580["recommended_psu_w"], 600)
        self.assertEqual((b580["bandwidth_gbps"], b580["pcie_interface"]), (456.0, "PCI Express 4.0 x8"))

    def test_extended_specs_persist_to_database(self):
        rows = collector.parse_intel([table([
            ["Vertical Segment", "Desktop"],
            ["Model Number", "B580"],
            ["Microarchitecture", "Xe2"],
            ["Xe-cores", "20"],
            ["Graphics Clock", "2670 MHz"],
            ["Total Board Power (TBP)", "190 W"],
            ["Recommended PSU", "600 W"],
            ["Memory", "12 GB GDDR6"],
            ["Graphics Memory Interface", "192 bit"],
        ])], "https://www.intel.com/content/www/us/en/products/sku/241598/intel-arc-b580-graphics/specifications.html")
        with tempfile.TemporaryDirectory() as tmp:
            temp_db = Path(tmp) / "test_hardware.db"
            with patch.object(database, "DB_PATH", temp_db):
                database.save_gpus(rows, brand="intel")
                saved = database.get_gpus()
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["architecture"], "Xe2")
        self.assertEqual(saved[0]["compute_units"], 20)
        self.assertEqual(saved[0]["compute_unit_type"], "Xe-Cores")
        self.assertEqual(saved[0]["base_clock_mhz"], 2670)
        self.assertEqual(saved[0]["tdp_w"], 190)
        self.assertEqual(saved[0]["recommended_psu_w"], 600)

    def test_amd_upper_bounds_and_ambiguous_specs(self):
        item = copy.deepcopy(AMD_SAMPLE["items"][4])
        fields = item["elements"]
        fields["name"]["formatValue"] = "AMD Radeon RX 9060 XT LP"
        fields.update(typicalBoardPowerDesktop={"formatValue": "Up to 140W"},
                      boostFrequency={"formatValue": "Up to 3", "suffix": " GHz"},
                      memoryBandwidth={"formatValue": "Up to 320 GB/s"})
        rows, skipped = collector.parse_amd_payload({"items": [item]})
        self.assertFalse(skipped)
        self.assertEqual((rows[0]["tdp_w"], rows[0]["boost_clock_mhz"], rows[0]["bandwidth_gbps"]),
                         (140, 3000, 320))
        self.assertIsNone(rows[0]["recommended_psu_w"])
        self.assertIsNone(collector.parse_watts("Up to 60-80 W"))
        self.assertIsNone(collector.parse_clock_mhz("2400-2600 MHz"))
        self.assertEqual(collector.parse_clock_mhz("Up to 2,400 MHz"), 2400)
        self.assertEqual(collector.parse_bandwidth_gbps("1,024.5 GB/s"), 1024.5)
        self.assertIsNone(collector.parse_int_spec("8,16"))
        self.assertIsNone(collector.parse_bandwidth_gbps("320 Gb/s"))

    def test_intel_psu_labels_do_not_supply_board_power(self):
        for label in ("Minimum System Power", "Required System Power"):
            with self.subTest(label=label):
                rows = collector.parse_intel([table([
                    ["Vertical Segment", "Desktop"], ["Model Number", "B580"],
                    ["Memory", "12 GB GDDR6"], ["Graphics Memory Interface", "192 bit"],
                    [label, "600 W"],
                ])], "https://www.intel.com/products/sku/241598/specifications.html")
                self.assertEqual(rows[0]["recommended_psu_w"], 600)
                self.assertIsNone(rows[0]["tdp_w"])


class BrowserLaunchTests(unittest.TestCase):
    def test_launch_modes_and_cleanup(self):
        for brand in ("amd", "intel", "nvidia"):
            for headless in (True, False):
                with self.subTest(brand=brand, headless=headless):
                    playwright = Mock()
                    launch = playwright.chromium.launch
                    with self.assertRaisesRegex(ValueError, "bad data"):
                        with collector.collector_page(playwright, brand, headless) as page:
                            self.assertIs(page, launch.return_value.new_page.return_value)
                            raise ValueError("bad data")
                    background_amd = brand == "amd" and headless
                    options = launch.call_args.kwargs
                    self.assertEqual(options["headless"], headless and brand != "amd")
                    self.assertIn("--disable-http2", options["args"])
                    self.assertEqual("--window-position=-2400,-2400" in options["args"], background_amd)
                    self.assertEqual("--window-size=1280,800" in options["args"], background_amd)
                    launch.return_value.close.assert_called_once_with()


class BrowserError(Exception):
    pass


class BrowserTimeout(BrowserError):
    pass


class NavigationTests(unittest.TestCase):
    def setUp(self):
        api = types.ModuleType("playwright.sync_api")
        api.Error, api.TimeoutError = BrowserError, BrowserTimeout
        self.modules = patch.dict(sys.modules, {"playwright.sync_api": api})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.sleep = patch.object(collector.time, "sleep")
        self.sleep.start()
        self.addCleanup(self.sleep.stop)
        self.page = Mock(url=collector.AMD_URL)
        self.page.goto.return_value = Mock(status=200)

    def test_navigation_waits_for_commit_not_third_party_scripts(self):
        collector.navigate(self.page, collector.AMD_URL, "amd.com")
        self.assertEqual(self.page.goto.call_args.kwargs["wait_until"], "commit")

    def test_one_transient_retry(self):
        self.page.goto.side_effect = [BrowserTimeout("slow"), Mock(status=200)]
        collector.navigate(self.page, collector.AMD_URL, "amd.com")
        self.assertEqual(self.page.goto.call_count, 2)

    def test_permanent_timeout_is_bounded(self):
        self.page.goto.side_effect = BrowserTimeout("slow")
        with self.assertRaisesRegex(RuntimeError, "Could not open"):
            collector.navigate(self.page, collector.AMD_URL, "amd.com")
        self.assertEqual(self.page.goto.call_count, 2)

    def test_http_denial_is_not_retried_or_treated_as_data(self):
        self.page.goto.return_value = Mock(status=403)
        with self.assertRaisesRegex(RuntimeError, "HTTP 403"):
            collector.navigate(self.page, collector.AMD_URL, "amd.com")
        self.assertEqual(self.page.goto.call_count, 1)

    def test_official_host_required(self):
        self.page.url = "https://amd.com.example.org/"
        with self.assertRaisesRegex(RuntimeError, "Unexpected redirect"):
            collector.navigate(self.page, collector.AMD_URL, "amd.com")


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.db = types.ModuleType("database")
        self.db.DB_PATH = "temporary-test-only.db"
        self.db.init_database, self.db.save_gpus = Mock(), Mock()
        modules = patch.dict(sys.modules, {"database": self.db})
        modules.start()
        self.addCleanup(modules.stop)

    def test_uppercase_brand_and_preview_do_not_write(self):
        rows, _ = collector.parse_amd_payload(AMD_SAMPLE)
        with patch.object(collector, "collect_gpus", return_value=rows) as collect, redirect_stdout(io.StringIO()):
            self.assertEqual(collector.main(["--brand", "AMD", "--show-browser"]), 0)
        collect.assert_called_once_with(["amd"], headless=False)
        self.db.init_database.assert_not_called()
        self.db.save_gpus.assert_not_called()

    def test_save_only_writes_validated_result(self):
        rows, _ = collector.parse_amd_payload(AMD_SAMPLE)
        with patch.object(collector, "collect_gpus", return_value=rows), redirect_stdout(io.StringIO()):
            self.assertEqual(collector.main(["--brand", "amd", "--save"]), 0)
        self.db.save_gpus.assert_called_once_with(rows)

    def test_failed_collection_never_touches_database(self):
        with patch.object(collector, "collect_gpus", side_effect=RuntimeError("No official data")):
            self.assertEqual(collector.main(["--brand", "amd", "--save"]), 1)
        self.db.init_database.assert_not_called()
        self.db.save_gpus.assert_not_called()


if __name__ == "__main__":
    unittest.main()
