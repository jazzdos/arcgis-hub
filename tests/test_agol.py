"""agol.py imports arcgis lazily; the fake behaves like the client the publisher uses."""

import subprocess
import sys
from pathlib import Path

import pandas as pd

from arcgis_hub.fgdb import write_zipped_fgdb
from arcgis_hub.layers import Layer
from tests.fakes import FakeClient


def test_importing_agol_does_not_import_arcgis() -> None:
    code = "import sys, arcgis_hub.agol; print('arcgis' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"


def test_fake_add_publish_overwrite_count(tmp_path: Path) -> None:
    layer = Layer("t", "T", "table", pd.DataFrame({"a": [1, 2]}), "s", "l", "a", "2026-12-08")
    client = FakeClient()
    zip_path = write_zipped_fgdb(layer, tmp_path)
    source = client.add_fgdb(zip_path, "T", ["arcgis-hub", "layer:t"], "folder")
    service = client.publish(source, "arcgis_hub_t")
    assert client.count(service) == 2
    write_zipped_fgdb(
        Layer("t", "T", "table", pd.DataFrame({"a": [1]}), "s", "l", "a", "x"), tmp_path
    )
    client.overwrite(service, zip_path)
    assert client.count(service) == 1
    assert {item.type for item in client.items("arcgis-hub")} == {
        "File Geodatabase",
        "Feature Service",
    }
    assert all(item.access == "private" for item in client.items("arcgis-hub"))
