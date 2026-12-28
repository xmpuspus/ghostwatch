"""Bake one timeline record per mapped project from pinned local public records."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
from pyproj import Transformer
from shapely import Point, box, make_valid
from shapely.geometry import shape
from shapely.ops import nearest_points, transform
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "web/public/data"
RAW = ROOT / "data/raw/timeline"
ATLAS = "flood_control__floodcontrol_data__0__20251004_233415.csv"
CARINA = "flood_carina_2024.geojson"
CARINA_META = "flood_carina_2024_meta.json"
ID_PATTERN = re.compile(r"[A-Z0-9]{4,20}")
SOURCE_DATA = {
    "contract": "https://huggingface.co/datasets/bettergovph/dpwh-transparency-data",
    "archive": "https://github.com/xmpuspus/atlas-ph",
    "radar": "https://github.com/xmpuspus/floodwatch-ph",
    "optical": "https://tulaypinoy.ph/methodology/",
    "wayback": "https://livingatlas.arcgis.com/wayback/",
}
TO_METRES = Transformer.from_crs("EPSG:4326", "EPSG:32651", always_xy=True)
TO_WGS84 = Transformer.from_crs("EPSG:32651", "EPSG:4326", always_xy=True)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n",
        encoding="utf-8",
    )


def amount(value: object) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, 2) if math.isfinite(number) and number > 0 else None


def record_date(value: object) -> str | None:
    if pd.isna(value):
        return None
    if isinstance(value, date):
        return value.isoformat()[:10]
    if isinstance(value, str):
        for pattern in ("%Y-%m-%d", "%m/%d/%Y"):
            try:
                return datetime.strptime(value, pattern).date().isoformat()
            except ValueError:
                continue
    return None


def archive_by_contract(path: Path) -> dict:
    """Retain a field only when rows for that contract agree on its stated value."""
    matches = defaultdict(list)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            contract_id = row.get("ContractID", "")
            if not ID_PATTERN.fullmatch(contract_id):
                continue
            matches[contract_id].append(
                {
                    "approvedBudget": amount(row["ABC"]),
                    "contractValue": amount(row["ContractCost"]),
                    "actualCompletion": record_date(row["CompletionDateActual"]),
                    "start": record_date(row["StartDate"]),
                }
            )
    out = {}
    for contract_id, rows in matches.items():
        facts = {}
        conflicts = []
        for key in rows[0]:
            values = {row[key] for row in rows if row[key] is not None}
            if len(values) == 1:
                facts[key] = values.pop()
            elif values:
                conflicts.append(key)
        if conflicts:
            facts["conflicts"] = conflicts
        out[contract_id] = facts
    return out


def audit_by_contract(document: dict) -> dict:
    audit = defaultdict(list)
    for row in document["rows"]:
        contract_id = row["contract_id"]
        url = row["source_url"]
        if (
            isinstance(contract_id, str)
            and ID_PATTERN.fullmatch(contract_id)
            and isinstance(url, str)
            and urlsplit(url).scheme == "https"
            and urlsplit(url).hostname
            and record_date(row.get("source_published"))
        ):
            audit[contract_id].append(
                {
                    "date": record_date(row["source_published"]),
                    "url": url,
                    "publisher": row["source_org"],
                }
            )
    return audit


def map_projects(public: Path) -> dict:
    projects = {}
    for filename in ("highlights.json", "context.json"):
        for feature in read_json(public / filename)["data"]["features"]:
            props = feature["properties"]
            contract_id = props["id"]
            if not ID_PATTERN.fullmatch(contract_id) or contract_id in projects:
                raise ValueError(f"Invalid or repeated mapped contract: {contract_id!r}")
            projects[contract_id] = (props, feature["geometry"]["coordinates"])
    return projects


def radar_frames(collection: dict, meta: dict):
    dates = [item["date"] for item in meta["dates"]]
    counts = Counter(feature["properties"]["date"] for feature in collection["features"])
    if counts != Counter({item["date"]: item["n_polygons"] for item in meta["dates"]}):
        raise ValueError("Carina observations and pass metadata differ")
    frames = {
        date: STRtree(
            [
                transform(TO_METRES.transform, make_valid(shape(feature["geometry"])))
                for feature in collection["features"]
                if feature["properties"]["date"] == date
            ]
        )
        for date in dates
    }
    return dates, frames, box(*meta["bbox"])


def radar_relation(coordinates: list, frames: dict, study_area) -> list | None:
    point = Point(*coordinates)
    if not study_area.covers(point):
        return None
    projected = transform(TO_METRES.transform, point)
    out = []
    for tree in frames.values():
        nearest = tree.geometries[tree.nearest(projected)]
        distance = projected.distance(nearest)
        boundary_point = nearest_points(projected, nearest)[1]
        nearest_lng, nearest_lat = TO_WGS84.transform(boundary_point.x, boundary_point.y)
        out.append([round(distance), round(nearest_lng, 6), round(nearest_lat, 6), distance == 0])
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", type=Path, default=PUBLIC)
    parser.add_argument("--raw", type=Path, default=RAW)
    parser.add_argument("--dpwh", type=Path, default=ROOT / "data/raw/dpwh/dpwh_projects.parquet")
    parser.add_argument("--out", type=Path, default=PUBLIC / "timeline")
    args = parser.parse_args()

    maps = map_projects(args.public)
    atlas = archive_by_contract(args.raw / ATLAS)
    audit = audit_by_contract(read_json(args.raw / "_coa_flagged.json"))
    cases = {case["project_id"] for case in read_json(args.public / "cases.json")["data"]}
    dpwh = pd.read_parquet(
        args.dpwh, columns=["contractId", "budget", "startDate", "completionDate"]
    )
    dpwh = dpwh[dpwh["contractId"].isin(maps)]
    if dpwh["contractId"].duplicated().any():
        raise ValueError("The DPWH snapshot contains duplicate map contract IDs")
    records = dpwh.set_index("contractId").to_dict("index")
    if maps.keys() != records.keys():
        raise ValueError("The DPWH snapshot and the map snapshot do not cover the same IDs")

    carina_meta = read_json(args.raw / CARINA_META)
    radar = read_json(args.raw / CARINA)
    dates, frames, study_area = radar_frames(radar, carina_meta)
    tiles = defaultdict(dict)
    for contract_id, (props, coordinates) in sorted(maps.items()):
        row = records[contract_id]
        if amount(row["budget"]) != amount(props["contract_amount"]):
            raise ValueError(f"Map and DPWH budgets differ for {contract_id}")
        record = {
            "title": props["title"],
            "district": props["district"],
            "position": coordinates,
            "budget": amount(row["budget"]),
            "start": record_date(row["startDate"]),
            "completion": record_date(row["completionDate"]),
            "case": contract_id in cases,
        }
        if contract_id in atlas:
            record["archive"] = atlas[contract_id]
        if contract_id in audit:
            record["audit"] = audit[contract_id]
        relation = radar_relation(coordinates, frames, study_area)
        if relation is not None:
            record["radar"] = relation
        tiles[contract_id[:2]][contract_id] = record

    names = []
    for key, contracts in sorted(tiles.items()):
        filename = f"contracts-{key}.json"
        write_json(args.out / filename, contracts)
        names.append(filename)
    # Keep the original geometry and provenance. The browser filters by acquisition date.
    write_json(args.out / "carina.geojson", radar)
    names.append("carina.geojson")
    map_manifest = read_json(args.public / "manifest.json")
    write_json(
        args.out / "index.json",
        {
            "schema": 1,
            "contracts": len(maps),
            "dpwhRevision": map_manifest["source_revision"],
            "dpwhDate": map_manifest["source_date"],
            "archiveDate": "2025-10-04",
            "auditDate": "2026-05-18",
            "radarDates": dates,
            "radarStudyArea": carina_meta["aoi_name"],
            "sources": SOURCE_DATA,
            "inputs": {
                path.name: sha256(path)
                for path in (
                    args.dpwh,
                    args.raw / ATLAS,
                    args.raw / CARINA,
                    args.raw / CARINA_META,
                    args.raw / "_coa_flagged.json",
                    args.public / "highlights.json",
                    args.public / "context.json",
                    args.public / "cases.json",
                )
            },
            "files": {name: sha256(args.out / name) for name in names},
        },
    )
    print(f"{len(maps):,} timelines in {len(tiles)} shards, {len(dates)} Carina acquisitions")


if __name__ == "__main__":
    main()
