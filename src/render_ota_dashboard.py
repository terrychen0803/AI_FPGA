"""Render the verified RF capture into a portable interactive presentation."""
from pathlib import Path
import base64
import json
import mimetypes
import argparse
from payload import decode


def data_uri(path):
    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    assets = args.assets

    def read(name):
        return json.loads((assets / name).read_text())

    summary = read("coexist_demo_summary.json")
    comparison = read("comparison.json")
    stats = read("snapshot_decode_statistics.json")
    if not summary["passed"] or not summary["actual_vart_capture_overlap_verified"]:
        raise ValueError("Verified same-image data required")

    tx = {v["sequence"]: v for v in read("observations.json")}
    records = []
    for entry in read("received_records.json"):
        raw = bytes.fromhex(entry["payload_hex"])
        rx = decode(raw)
        obs = tx[rx["sequence"]]
        if raw.hex() != obs["payload_hex"].lower():
            raise ValueError("Received bytes differ from transmitted payload")
        name = Path(obs["image"]).name
        records.append({
            "sequence": rx["sequence"],
            "name": name,
            "image": data_uri(assets / name),
            "detections": obs["detections"],
            "rx": rx,
            "payload": raw.hex(),
        })
    comparisons = comparison["per_image_output_comparison"]
    for record in records:
        matches = [v for v in comparisons if v["image"] == record["name"]]
        if not matches:
            raise ValueError(f"Missing benchmark comparison: {record['name']}")
        record["comparison"] = matches[0]
    data = {
        "records": records,
        "summary": summary,
        "stats": stats,
        "cpu": comparison["cpu_metrics"]["total_ms"],
        "dpu": comparison["dpu_metrics"]["total_ms"],
        "speedup": comparison["application_speedup"],
        "charts": {key: data_uri(assets / name) for key, name in {
            "constellation": "application_constellation.png",
            "latency": "latency_comparison.png",
            "jitter": "latency_jitter.png",
        }.items()},
    }
    template = Path(__file__).with_name("ota_dashboard.html").read_text()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(template.replace("__DEMO_DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")))


if __name__ == "__main__":
    main()
