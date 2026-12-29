"""Transfer a versioned snapshot to a pre-existing container or filesystem."""
import json
import os
import shutil
import tempfile
from pathlib import Path

from lake.bronze import digest


class Local:
    def __init__(self, root):
        self.root = Path(root)

    def put(self, key, path):
        target = self.root / key
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as out, path.open("rb") as stream:
            shutil.copyfileobj(stream, out)

    def get(self, key, out):
        with (self.root / key).open("rb") as stream:
            shutil.copyfileobj(stream, out)


class Blob:
    def __init__(self):
        from azure.identity import DefaultAzureCredential
        from azure.storage.blob import ContainerClient

        name = os.environ["LAKE_CONTAINER"]
        if os.getenv("AZURITE_CONNECTION_STRING"):
            self.client = ContainerClient.from_connection_string(os.environ["AZURITE_CONNECTION_STRING"], name)
        else:
            self.client = ContainerClient(os.environ["LAKE_ENDPOINT"], name, DefaultAzureCredential())

    def put(self, key, path):
        with path.open("rb") as stream:
            self.client.upload_blob(key, stream, overwrite=False)

    def get(self, key, out):
        self.client.download_blob(key).readinto(out)


class Gen2:
    def __init__(self):
        from azure.identity import DefaultAzureCredential
        from azure.storage.filedatalake import DataLakeServiceClient

        service = DataLakeServiceClient(os.environ["LAKE_ENDPOINT"], credential=DefaultAzureCredential())
        self.fs = service.get_file_system_client(os.environ["LAKE_CONTAINER"])

    def put(self, key, path):
        from azure.core.exceptions import ResourceExistsError

        for directory in reversed(Path(key).parents):
            if directory != Path("."):
                try:
                    self.fs.create_directory(directory.as_posix())
                except ResourceExistsError:
                    pass
        with path.open("rb") as stream:
            self.fs.get_file_client(key).upload_data(stream, overwrite=False)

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
