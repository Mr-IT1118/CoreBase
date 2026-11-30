"""GPU schema upgrade and search regression tests using temporary SQLite databases."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import database


class GpuMigrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "hardware.db"
        location = patch.object(database, "DB_PATH", self.path)
        location.start()
        self.addCleanup(location.stop)

    def legacy_schema(self, version):
        # v1 and v2 differ only in the GPU form CHECK. Build a v1 fixture with
        # the narrower constraint, including the original FTS triggers and indexes.
        class V1Connection(sqlite3.Connection):
            def execute(self, sql, *params):
                if version == 1 and sql.startswith("CREATE TABLE gpus "):
                    sql = sql.replace(",'Data Center'", "")
                return super().execute(sql, *params)

        database.init_database()
        with closing(sqlite3.connect(self.path, factory=V1Connection)) as db, db:
            db.execute("DROP TABLE gpus")
            database._create_main(db, "gpus", version)
            database._create_gpu_indexes(db, version)
            database._create_fts_triggers(db, "gpus", "GPU", version)
            db.execute(f"PRAGMA user_version={version}")

    def test_v1_backup_upgrade_and_indexes(self):
        self.legacy_schema(1)
        with closing(database.connect()) as db, db:
            db.execute("""INSERT INTO gpus(product_id,brand,model,vram_gb,vram_type)
                          VALUES ('nvidia-rtx','NVIDIA','GeForce RTX',16,'GDDR6')""")
            db.execute("""INSERT INTO cpus(product_id,brand,model) VALUES ('intel-core','Intel','Core')""")
            db.execute("""INSERT INTO sync_logs(category,brand,status,records_upserted,records_skipped,
                          started_at,finished_at) VALUES ('GPU','NVIDIA','success',1,0,'start','finish')""")
            original = dict(db.execute("SELECT * FROM gpus").fetchone())
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE gpus SET form_factor='Data Center'")

        database.init_database()
        database.init_database()
        backups = list(self.path.parent.glob("backups/hardware-v1-*.db"))
        self.assertEqual(len(backups), 1)
        with closing(sqlite3.connect(backups[0])) as copy:
            self.assertEqual(copy.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(copy.execute("SELECT created_at FROM gpus").fetchone()[0], original["created_at"])
        with closing(database.connect()) as db, db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
            self.assertEqual(dict(db.execute("SELECT * FROM gpus").fetchone()), dict(original, vram_mb=16384))
            self.assertEqual(db.execute("SELECT finished_at FROM sync_logs").fetchone()[0], "finish")
            indexes = {r["name"] for r in db.execute("PRAGMA index_list(gpus)")}
            self.assertTrue({"gpus_brand_form_vram", "gpus_memory_bus"} <= indexes)
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE cpus SET form_factor='Data Center'")
        self.assertEqual(len(database.search_hardware("Core")), 1)
        self.assertEqual(len(database.search_hardware("rtx 16gb")), 1)
        database.save_gpus([dict(brand="NVIDIA", model="H200 NVL", vram_gb=141, vram_type="HBM3E",
                                 bandwidth_gbps="4.8 TB/s")])
        row, = database.get_gpus("Data Center")
        self.assertEqual((row["series"], row["bandwidth_gbps"]), ("H Series", 4800))
        with closing(database.connect()) as db, db:
            db.execute("UPDATE gpus SET series='Renamed' WHERE form_factor='Data Center'")
        self.assertEqual(len(database.search_hardware("Renamed")), 1)
        with closing(database.connect()) as db, db:
            db.execute("DELETE FROM gpus WHERE form_factor='Data Center'")
        self.assertEqual(database.search_hardware("Renamed"), [])

    def test_v2_preserves_keys_fields_timestamps_and_search(self):
        self.legacy_schema(2)
        with closing(database.connect()) as db, db:
            for name, gb, kind in [("GeForce RTX 4090", 24, "GDDR6X"), ("H100 SXM", 80, "HBM3")]:
                row = database._normalize("GPU", dict(brand="NVIDIA", model=name, vram_gb=gb, vram_type=kind))
                db.execute("""INSERT INTO gpus(product_id,brand,model,vram_gb,vram_type)
                              VALUES (:product_id,:brand,:model,:vram_gb,:vram_type)""", row)
            before = [dict(r) for r in db.execute("SELECT * FROM gpus ORDER BY product_id")]
            hits = db.execute("SELECT count(*) FROM hardware_fts WHERE hardware_fts MATCH '80gb'").fetchone()[0]
        database.init_database()
        backup, = self.path.parent.glob("backups/*-v2-*.db")
        with closing(sqlite3.connect(backup)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)
        with closing(database.connect()) as db:
            actual = [dict(r) for r in db.execute("SELECT * FROM gpus ORDER BY product_id")]
            self.assertEqual(actual, [dict(r, vram_mb=r["vram_gb"] * 1024) for r in before])
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(len(database.search_hardware("80gb")), hits)
        self.assertEqual(len(database.search_hardware("81920mb")), 1)

    def test_v0_upgrade_and_brand_scoped_classification(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE gpus(product_id,model)")
            db.execute("INSERT INTO gpus VALUES ('nvidia-legacy','NVIDIA GeForce RTX 3070 [8 GB GDDR6]')")
        database.init_database()
        with closing(database.connect()) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
        self.assertEqual(len(database.get_gpus()), 1)
        self.assertEqual(len(list(self.path.parent.glob("backups/hardware-v0-*.db"))), 1)
        database.save_gpus([dict(brand=brand, model=model, vram_gb=8, vram_type="GDDR6")
                            for brand, model in (("Intel", "Arc A770"), ("Intel", "B580"),
                                                 ("NVIDIA", "RTX A4000"), ("NVIDIA", "GH200"))])
        self.assertEqual([r["model"] for r in database.get_gpus("Data Center")], ["NVIDIA GH200"])

    def test_future_version_is_rejected(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA user_version=4")
        original = self.path.read_bytes()
        with self.assertRaisesRegex(RuntimeError, "Unsupported database version 4"):
            database.init_database()
        self.assertEqual(self.path.read_bytes(), original)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 4)
            self.assertEqual(db.execute("SELECT name FROM sqlite_master").fetchall(), [])
