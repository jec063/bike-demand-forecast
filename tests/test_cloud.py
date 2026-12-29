import json
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from lake.bronze import digest, partition
from lake.catalog import LAYERS, catalog
from lake.cloud import audit, main
from lake.demo import demo
from lake.storage import Blob, Gen2, Local, settings
from lake.sync import index_key, object_key, read_index, recover, sync


class SyncTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.root = self.tmp / "source"
        self.store = Local(self.tmp / "remote")
        self.month = "2030-01"
        demo(self.root)

    def push(self, name="one", **kwargs):
        report = audit("sync", "local")
        sync(self.root, self.store, name, LAYERS, [self.month], report, **kwargs)
        return report

    def test_preview_and_rerun(self):
        preview = self.push(dry_run=True)
        self.assertFalse(self.store.root.exists())
        first = self.push()
        self.assertEqual(first["uploaded"], 11)
        self.assertEqual(preview["planned_bytes"], first["bytes_sent"])
        second = self.push()
        self.assertEqual(
            (second["uploaded"], second["bytes_sent"], second["skipped"]), (0, 0, 11)
        )
        dest = self.tmp / "restored"
        recover(self.store, "one", second, dest, self.root)
        self.assertEqual(
            catalog(dest, LAYERS, [self.month])["quality"]["gold/2030-01"]["flows"],
            [13, 12, 6],
        )
        with self.assertRaises(FileExistsError):
            recover(self.store, "one", second, dest)

    def test_corrected_manifest_and_immutable_name(self):
        self.push()
        file = partition(self.root / "silver", self.month) / "manifest.json"
        file.write_text(file.read_text() + "\n")
        preview = self.push(dry_run=True)
        self.assertEqual(preview["conflicts"], [index_key("one")])
        with self.assertRaises(FileExistsError):
            self.push()
        new = self.push("two", base="one")
        self.assertEqual(len(new["changed"]), 1)
        self.assertEqual(new["uploaded"], 1)
        recover(self.store, "one", new)
        recover(self.store, "two", new, source=self.root)

    def test_interrupt_and_resume(self):
        original = self.store.put
        written = []

        def stop(key, path):
            if len(written) == 3:
                raise OSError("interrupted")
            original(key, path)
            written.append(key)

        with patch.object(self.store, "put", stop), self.assertRaises(OSError):
            self.push()
        self.assertFalse(self.store.inventory("snapshots"))
        self.assertEqual(self.push()["uploaded"], 8)

    def test_missing_and_same_size_corruption(self):
        log = self.push()
        data = read_index(self.store, "one", log)
        key, info = next(iter(data["files"].items()))
        path = self.store.root / object_key(key, info)
        path.write_bytes(b"x" * path.stat().st_size)
        dest = self.tmp / "restore"
        with self.assertRaisesRegex(ValueError, "checksum"):
            recover(self.store, "one", log, dest)
        self.assertFalse(dest.exists())
        path.unlink()
        self.assertEqual(self.push()["uploaded"], 1)
        self.assertEqual(digest(path), info["sha256"])

    def test_incomplete_source_and_changed_bytes(self):
        file = partition(self.root / "gold", self.month) / "daily.parquet"
        file.write_bytes(b"corrupt")
        with self.assertRaises(ValueError):
            self.push()
        file.unlink()
        with self.assertRaises(FileNotFoundError):
            self.push()
        self.assertFalse(self.store.root.exists())

    def test_retry(self):
        put = self.store.put
        attempts = []

        def transient(key, path):
            if not attempts:
                attempts.append(key)
                raise TimeoutError()
            put(key, path)

        with patch.object(self.store, "put", transient), patch("lake.sync.time.sleep"):
            self.assertEqual(self.push()["retries"], 1)

    def test_auth_failure_is_redacted(self):
        report = self.tmp / "auth.json"
        env = {
            "LAKE_CONTAINER": "lake",
            "LAKE_ENDPOINT": "https://example.blob.core.windows.net",
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch("lake.cloud.Blob") as factory,
            patch(
                "sys.argv",
                [
                    "cloud",
                    "--root",
                    str(self.root),
                    "--report",
                    str(report),
                    "--backend",
                    "blob",
                    "auth",
                ],
            ),
        ):
            factory.return_value.inventory.side_effect = PermissionError(
                "secret-marker"
            )
            with self.assertRaises(SystemExit):
                main()
        self.assertEqual(json.loads(report.read_text())["error"], "PermissionError")
        self.assertNotIn("secret-marker", report.read_text())

    def test_emulator_isolation(self):
        env = {
            "LAKE_CONTAINER": "lake",
            "AZURITE_CONNECTION_STRING": "BlobEndpoint=https://example.blob.core.windows.net",
        }
        with patch.dict(os.environ, env, clear=True):
            for backend in ("gen2", "blob"):
                with self.assertRaises(ValueError):
                    settings(backend)
        with patch.dict(
            os.environ,
            {"LAKE_CONTAINER": "lake", "LAKE_ENDPOINT": "http://example.org"},
            clear=True,
        ):
            with self.assertRaises(ValueError):
                settings("gen2")

    def roundtrip(self, store):
        name = uuid.uuid4().hex
        log = audit("sync", "test")
        plan = audit("dry", "test")
        sync(self.root, store, name, ["gold"], [self.month], plan, dry_run=True)
        sync(self.root, store, name, ["gold"], [self.month], log)
        self.assertEqual(log["uploaded"], len(plan["upload"]))
        self.assertEqual(log["bytes_sent"], plan["planned_bytes"])
        self.assertEqual(log["uploaded"] + log["skipped"], 5)
        again = audit("sync", "test")
        sync(self.root, store, name, ["gold"], [self.month], again)
        self.assertEqual((again["bytes_sent"], again["skipped"]), (0, 5))
        recover(store, name, log, self.tmp / "copy", self.root)

    @unittest.skipUnless(os.getenv("AZURITE_CONNECTION_STRING"), "Requires Azurite")
    def test_azurite_snapshot(self):
        self.roundtrip(Blob())

    @unittest.skipUnless(
        os.getenv("BIKE_APPROVED_AZURE_TEST") == "write-demo", "Requires approved Gen2"
    )
    def test_real_gen2(self):
        self.roundtrip(Gen2())

    def test_azure_write_requires_opt_in(self):
        report = self.tmp / "write.audit.json"
        env = {
            "LAKE_CONTAINER": "lake",
            "LAKE_ENDPOINT": "https://example.dfs.core.windows.net",
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch("lake.cloud.Gen2") as factory,
            patch(
                "sys.argv",
                [
                    "cloud",
                    "--root",
                    str(self.root),
                    "--report",
                    str(report),
                    "--backend",
                    "gen2",
                    "sync",
                    "example",
                    "2030-01",
                ],
            ),
        ):
            with self.assertRaises(SystemExit):
                main()
            factory.return_value.put.assert_not_called()
        self.assertEqual(json.loads(report.read_text())["error"], "PermissionError")

    def test_modified_snapshot_cannot_escape_restore(self):
        log = self.push()
        path = self.store.root / index_key("one")
        record = json.loads(path.read_text())
        record["files"]["../escape"] = next(iter(record["files"].values()))
        path.write_text(json.dumps(record))
        with self.assertRaises(ValueError):
            recover(self.store, "one", log, self.tmp / "copy")
        self.assertFalse((self.tmp / "copy").exists())

    def test_gen2_calls_with_mocked_services(self):
        try:
            import azure.storage.filedatalake
        except ImportError:
            self.skipTest("Install requirements-lake.txt for SDK mocks")
        env = {
            "LAKE_CONTAINER": "lake",
            "LAKE_ENDPOINT": "https://example.dfs.core.windows.net",
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch("lake.storage.credential") as token,
            patch("azure.storage.blob.ContainerClient") as blob,
            patch("azure.storage.filedatalake.DataLakeServiceClient") as dfs,
        ):
            store = Gen2()
            source = partition(self.root / "gold", self.month) / "manifest.json"
            store.put("snapshots/test.json", source)
            dfs.assert_called_once_with(
                env["LAKE_ENDPOINT"], credential=token.return_value
            )
            blob.assert_called_once_with(
                "https://example.blob.core.windows.net", "lake", token.return_value
            )
            store.fs.create_directory.assert_called_once_with("snapshots", if_none_match="*")
            self.assertFalse(store.client.upload_blob.call_args.kwargs["overwrite"])
            with tempfile.TemporaryFile() as out:
                store.get("snapshots/test.json", out)
                store.fs.get_file_client.return_value.download_file.return_value.readinto.assert_called_once_with(
                    out
                )

    def test_identity_selection(self):
        try:
            import azure.identity
        except ImportError:
            self.skipTest("Install requirements-lake.txt for SDK mocks")
        from lake.storage import credential

        for mode, factory in (
            ("default", "DefaultAzureCredential"),
            ("cli", "AzureCliCredential"),
            ("managed", "ManagedIdentityCredential"),
        ):
            with patch.dict(os.environ, LAKE_IDENTITY=mode), patch.object(
                azure.identity, factory
            ) as mocked:
                self.assertIs(credential(), mocked.return_value)
                mocked.assert_called_once_with()
