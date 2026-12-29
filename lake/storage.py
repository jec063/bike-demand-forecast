"""Local, Azure Blob and hierarchical namespace transports."""

import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from lake.bronze import digest


def settings(backend):
    name = os.environ.get("LAKE_CONTAINER", "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", name) or "--" in name:
        raise ValueError("Invalid container")
    emulator = os.getenv("AZURITE_CONNECTION_STRING")
    endpoint = os.getenv("LAKE_ENDPOINT", "")
    if emulator:
        pairs = [item.split("=", 1) for item in emulator.split(";") if item]
        fields = dict(pairs)
        if (
            len({key.lower() for key in fields}) != len(pairs)
            or fields.get("AccountName") != "devstoreaccount1"
            or not fields.get("AccountKey")
        ):
            raise ValueError("Expected default Azurite development account")
        url = urlsplit(fields.get("BlobEndpoint", ""))
        if (
            endpoint
            or backend != "blob"
            or url.hostname not in ("localhost", "127.0.0.1", "::1")
            or url.scheme != "http"
            or url.username
            or url.query
            or url.fragment
            or url.path.rstrip("/") != "/devstoreaccount1"
        ):
            raise ValueError("Use an isolated loopback Azurite endpoint")
    else:
        service = "dfs" if backend == "gen2" else "blob"
        if not re.fullmatch(
            r"https://[a-z0-9]{3,24}\." + service + r"\.core\.windows\.net", endpoint
        ):
            raise ValueError("Invalid Azure endpoint")
    return name, endpoint, emulator


def credential():
    from azure.identity import (
        AzureCliCredential,
        DefaultAzureCredential,
        ManagedIdentityCredential,
    )

    choices = {
        "default": DefaultAzureCredential,
        "cli": AzureCliCredential,
        "managed": ManagedIdentityCredential,
    }
    mode = os.getenv("LAKE_IDENTITY", "default")
    if mode not in choices:
        raise ValueError("Invalid identity mode")
    return choices[mode]()


class Local:
    def __init__(self, root):
        self.root = Path(root)

    def inventory(self, prefix):
        return {
            p.relative_to(self.root).as_posix(): p.stat().st_size
            for p in (self.root / prefix).rglob("*")
            if p.is_file()
        }

    def put(self, key, path):
        target = self.root / key
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            staged = Path(tmp) / "upload"
            shutil.copyfile(path, staged)
            os.link(staged, target)

    def get(self, key, out):
        with (self.root / key).open("rb") as stream:
            shutil.copyfileobj(stream, out)


class Blob:
    def __init__(self):
        from azure.storage.blob import ContainerClient

        name, endpoint, emulator = settings("blob")
        if emulator:
            fields = dict(item.split("=", 1) for item in emulator.split(";") if item)
            self.client = ContainerClient(
                fields["BlobEndpoint"], name, credential=fields["AccountKey"]
            )
        else:
            self.client = ContainerClient(endpoint, name, credential())

    def inventory(self, prefix):
        return {
            b.name: b.size
            for b in self.client.list_blobs(name_starts_with=prefix + "/")
        }

    def put(self, key, path):
        with path.open("rb") as stream:
            self.client.upload_blob(key, stream, overwrite=False)

    def get(self, key, out):
        self.client.download_blob(key).readinto(out)


class Gen2(Blob):
    """Use DFS for paths and reads, atomic create-only block blobs for uploads."""

    def __init__(self):
        from azure.storage.blob import ContainerClient
        from azure.storage.filedatalake import DataLakeServiceClient

        name, endpoint, _ = settings("gen2")
        identity = credential()
        self.fs = DataLakeServiceClient(
            endpoint, credential=identity
        ).get_file_system_client(name)
        self.client = ContainerClient(
            endpoint.replace(".dfs.", ".blob."), name, identity
        )

    def put(self, key, path):
        from azure.core.exceptions import ResourceExistsError, ResourceModifiedError

        for directory in reversed(Path(key).parents):
            if directory != Path("."):
                try:
                    self.fs.create_directory(directory.as_posix(), if_none_match="*")
                except (ResourceExistsError, ResourceModifiedError):
                    pass
        super().put(key, path)

    def get(self, key, out):
        self.fs.get_file_client(key).download_file().readinto(out)


def snapshot(root, store, prefix):
    files = {}
    for layer in ("bronze", "silver", "gold"):
        for path in sorted((root / layer).glob("year=*/month=*/**/*")):
            if path.is_file() and path.suffix in (".zip", ".json", ".parquet"):
                key = path.relative_to(root).as_posix()
                store.put(f"{prefix}/{key}", path)
                files[key] = digest(path)
    if not files:
        raise ValueError("Empty lake")
    with tempfile.TemporaryDirectory() as tmp:
        index = Path(tmp) / "index.json"
        index.write_text(json.dumps(files, indent=2))
        store.put(f"{prefix}/index.json", index)


def restore(root, store, prefix):
    if root.exists():
        raise FileExistsError(root)
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        stage = Path(tmp) / "lake"
        stage.mkdir()
        with tempfile.TemporaryFile() as stream:
            store.get(f"{prefix}/index.json", stream)
            stream.seek(0)
            files = json.load(stream)
        for key, sha in files.items():
            if Path(key).is_absolute() or ".." in Path(key).parts:
                raise ValueError("Unsafe snapshot key")
            path = stage / key
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out:
                store.get(f"{prefix}/{key}", out)
            if digest(path) != sha:
                raise ValueError("Snapshot checksum mismatch")
        stage.rename(root)
