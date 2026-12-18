"""Independent verification of blind extraction against data/reference/expected.json."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EXTRACTED = ROOT / "data" / "processed" / "requirements.json"
DEFAULT_REFERENCE = ROOT / "data" / "reference" / "expected.json"
DEFAULT_OUT = ROOT / "data" / "processed" / "verification.json"


def verify(
    extracted_path: Path = DEFAULT_EXTRACTED,
    reference_path: Path = DEFAULT_REFERENCE,
    out_path: Path = DEFAULT_OUT,
) -> dict:
    if not extracted_path.exists():
        raise FileNotFoundError(f"Missing extracted requirements: {extracted_path}")
    if not reference_path.exists():
        raise FileNotFoundError(f"Missing reference file: {reference_path}")

    ref_bytes = reference_path.read_bytes()
    ref_sha256 = hashlib.sha256(ref_bytes).hexdigest()
    ref_data = json.loads(ref_bytes.decode("utf-8"))
    ext_list = json.loads(extracted_path.read_text(encoding="utf-8"))
    reviewed = []
    summary = extracted_path.with_name("summary.json")
    if summary.is_file():
        decisions = ref_data.get("duplicate_adjudications", [])
        for conflict in json.loads(summary.read_bytes())["message_id_conflicts"]:
            decision = next((d for d in decisions if d["message_id"] == conflict["message_id"]
                             and sorted(d["mail_ids"]) == sorted(conflict["mail_ids"])), None)
            if not decision or decision["decision"] != "keep_separate":
                raise ValueError(f"Не разобрана коллизия: {conflict['files']}")
            reviewed.append({**decision, "files": conflict["files"]})

    ref_map = {(r["object"], r["field"]): r for r in ref_data.get("requirements", [])}
    ext_map = {(r["object"], r["field"]): r for r in ext_list}

    missing = []
    extra = []
    status_mismatches = []
    value_mismatches = []
    exact_matches = []
    source_mismatches = []

    for key, ref_item in sorted(ref_map.items()):
        if key not in ext_map:
            missing.append(
                {
                    "object": key[0],
                    "field": key[1],
                    "expected_status": ref_item["status"],
                    "expected_values": [v["value"] for v in ref_item.get("values", [])],
                    "reason": ref_item.get("reason", ""),
                }
            )
            continue
        ext_item = ext_map[key]
        ref_vals = sorted(str(v["value"]) for v in ref_item.get("values", []) if v.get("value") is not None)
        ext_vals = sorted(str(v) for v in ext_item.get("values", []) if v is not None)
        st_ok = ext_item["status"] == ref_item["status"]
        val_ok = ext_vals == ref_vals
        absent = [s for v in ref_item["values"] for s in v["sources"]
                  if not any(all(s.get(k) == a.get(k) for k in
                                 ("mail_id", "attachment", "attachment_sha256", "locator"))
                             and s["quote"] in a["quote"] for a in ext_item["sources"])]
        if ref_item["status"] == "Подтверждено" and ref_data.get("authority"):
            if ext_item.get("authority_mail_id") != ref_data["authority"]["mail_id"]:
                absent.append(ref_data["authority"])
        if absent:
            source_mismatches.append({"object": key[0], "field": key[1], "missing_sources": absent})
        if st_ok and val_ok:
            exact_matches.append({"object": key[0], "field": key[1], "status": ref_item["status"]})
        else:
            if not st_ok:
                status_mismatches.append(
                    {
                        "object": key[0],
                        "field": key[1],
                        "expected_status": ref_item["status"],
                        "actual_status": ext_item["status"],
                    }
                )
            if not val_ok:
                value_mismatches.append(
                    {
                        "object": key[0],
                        "field": key[1],
                        "expected_values": ref_vals,
                        "actual_values": ext_vals,
                    }
                )

    for key, ext_item in sorted(ext_map.items()):
        if key not in ref_map:
            extra.append(
                {
                    "object": key[0],
                    "field": key[1],
                    "actual_status": ext_item["status"],
                    "actual_values": ext_item.get("values", []),
                }
            )

    result = {
        "reference_schema_version": ref_data.get("schema_version"),
        "reviewed_collisions": reviewed,
        "reference_sha256": ref_sha256,
        "reference_total": len(ref_map),
        "extracted_total": len(ext_map),
        "exact_matches_count": len(exact_matches),
        "source_mismatches_count": len(source_mismatches),
        "source_mismatches": source_mismatches,
        "match_definition": "Объект, поле, статус и значения. Покрытие эталонных источников проверено отдельно.",
        "missing_count": len(missing),
        "extra_count": len(extra),
        "status_mismatches_count": len(status_mismatches),
        "value_mismatches_count": len(value_mismatches),
        "exact_matches": exact_matches,
        "missing": missing,
        "extra": extra,
        "status_mismatches": status_mismatches,
        "value_mismatches": value_mismatches,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify blind extraction against reference")
    parser.add_argument("--extracted", type=Path, default=DEFAULT_EXTRACTED)
    parser.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    res = verify(args.extracted, args.reference, args.out)
    print(
        f"Verified against reference ({res['reference_total']} fields): "
        f"{res['exact_matches_count']} exact, {res['missing_count']} missing, "
        f"{res['extra_count']} extra, {res['status_mismatches_count']} status mismatch."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
