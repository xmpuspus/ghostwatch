"""The static timeline matches the real map population and pins its evidence."""

import csv
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web/public/data"
TIMELINE = DATA / "timeline"
sys.path.insert(0, str(ROOT / "scripts"))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def record(contract_id):
    return read(TIMELINE / f"contracts-{contract_id[:2]}.json")[contract_id]


def test_every_searchable_project_has_one_record():
    metadata = read(TIMELINE / "index.json")
    rows = {}
    for file, sha in metadata["files"].items():
        path = TIMELINE / file
        assert hashlib.sha256(path.read_bytes()).hexdigest() == sha, file
        if file.startswith("contracts-"):
            shard = read(path)
            assert not (rows.keys() & shard.keys()), file
            rows.update(shard)

    mapped = {}
    for file in ["highlights.json", "context.json"]:
        assert hashlib.sha256((DATA / file).read_bytes()).hexdigest() == metadata["inputs"][file]
        for feature in read(DATA / file)["data"]["features"]:
            mapped[feature["properties"]["id"]] = feature
    assert len(rows) == metadata["contracts"] > 0
    assert rows.keys() == mapped.keys()
    for contract_id, row in rows.items():
        assert row["position"] == mapped[contract_id]["geometry"]["coordinates"]
        assert row["title"] == mapped[contract_id]["properties"]["title"]


def test_capalangan_creek_is_near_carina_water_without_point_intersection():
    index = read(TIMELINE / "index.json")
    row = record("19CG0158")
    assert index["radarDates"] == ["2024-07-10", "2024-07-22", "2024-07-30", "2024-08-03"]
    assert row["case"]
    assert row["budget"] == pytest.approx(18_604_467.68)
    assert row["start"] == "2019-09-05"
    assert row["completion"] == "2019-12-03"
    assert "archive" not in row and "audit" not in row
    assert [observation[0] for observation in row["radar"]] == [3712, 122, 122, 2221]
    assert all(not observation[3] for observation in row["radar"])


def test_san_ysiro_distinguishes_approved_budget_and_contract_cost():
    row = record("22DN0068")
    assert row["budget"] == pytest.approx(48_946_916.50)
    assert row["archive"]["approvedBudget"] == 49_000_000
    assert row["archive"]["contractValue"] == pytest.approx(48_946_916.50)
    assert row["archive"]["actualCompletion"] == "2022-10-25"
    assert row["radar"][2][0] > 17_000
    assert row["radar"][2][3] is False


def test_exported_geometry_matches_each_carina_distance():
    pytest.importorskip("shapely")
    pytest.importorskip("pyproj")
    from pyproj import Transformer
    from shapely.geometry import Point, shape
    from shapely.ops import transform

    index = read(TIMELINE / "index.json")
    radar = read(TIMELINE / "carina.geojson")
    row = record("19CG0158")
    project = Transformer.from_crs("EPSG:4326", "EPSG:32651", always_xy=True).transform
    point = transform(project, Point(*row["position"]))
    for day, (metres, lng, lat, intersects) in zip(index["radarDates"], row["radar"], strict=True):
        polygons = [
            transform(project, shape(feature["geometry"]))
            for feature in radar["features"]
            if feature["properties"]["date"] == day
        ]
        nearest = min(polygons, key=point.distance)
        boundary = transform(project, Point(lng, lat))
        assert point.distance(nearest) == pytest.approx(metres, abs=0.5)
        assert nearest.distance(boundary) < 0.1
        assert nearest.intersects(point) == intersects


def test_project_outside_captured_area_has_no_reading():
    row = record("24BG0258")
    assert not row["case"]
    assert "radar" not in row and "audit" not in row


def test_exact_contract_lookup_does_not_choose_between_disagreeing_rows(tmp_path):
    pytest.importorskip("shapely")
    pytest.importorskip("pyproj")
    import bake_contract_timeline as bake

    path = tmp_path / "archive.csv"
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["ContractID", "ABC", "ContractCost", "CompletionDateActual", "StartDate"])
        writer.writerow(["19CG0158", "250", "200", "2024-02-03", "01/02/2024"])
        writer.writerow(["19CG0158", "250", "230", "2024-02-03", "01/02/2024"])
        writer.writerow(["19CG0158-duplicate?", "900", "42", "2024-02-03", "01/02/2024"])
    assert bake.archive_by_contract(path) == {
        "19CG0158": {
            "approvedBudget": 250.0,
            "actualCompletion": "2024-02-03",
            "start": "2024-01-02",
            "conflicts": ["contractValue"],
        }
    }


def test_audit_join_requires_exact_contract_and_a_source():
    pytest.importorskip("shapely")
    pytest.importorskip("pyproj")
    import bake_contract_timeline as bake

    row = {
        "contract_id": "19CG0158",
        "source_published": "2026-05-18",
        "source_org": "COA",
        "source_url": "https://www.coa.gov.ph/",
    }
    assert list(bake.audit_by_contract({"rows": [row]})) == ["19CG0158"]
    assert not bake.audit_by_contract(
        {"rows": [dict(row, contract_id=None), dict(row, source_url="javascript:0")]}
    )
