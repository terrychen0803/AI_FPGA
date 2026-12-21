"""Build an offline project demonstration from verified RF and benchmark artifacts."""
import argparse
import html
import json
import os
from pathlib import Path

from payload import decode


def read(path):
    return json.loads(path.read_text())


def relative(path, directory):
    return html.escape(os.path.relpath(path, directory), quote=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rf-run", type=Path, required=True)
    parser.add_argument("--comparison", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    rf = args.rf_run.resolve()
    comp = args.comparison.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = read(rf / "coexist_demo_summary.json")
    benchmark = read(comp / "comparison.json")
    if not report["passed"] or not report["actual_vart_capture_overlap_verified"]:
        raise ValueError("A verified coexist run is required")
    tx = {x["sequence"]: x for x in read(rf / "dpu/observations.json")}
    cards = []
    for raw in read(rf / "rf/received_records.json"):
        rx = decode(bytes.fromhex(raw["payload_hex"]))
        item = tx[rx["sequence"]]
        if item["payload_hex"].lower() != raw["payload_hex"].lower():
            raise ValueError("TX and received bytes differ")
        name = Path(item["image"]).name
        image = relative(root / "images" / name, out)
        x1, y1, x2, y2 = rx["bbox_normalized"]
        box = (f"left:{100*x1:.4f}%;top:{100*y1:.4f}%;"
               f"width:{100*(x2-x1):.4f}%;height:{100*(y2-y1):.4f}%")
        # The receiver view uses coordinates directly from decoded RF payload.
        cards.append(f"""<article><h3>{html.escape(name)} · #{rx['sequence']}</h3>
        <div class="split"><div><label>TX 原始交通影像</label><img src="{image}" alt="{html.escape(name)}"></div>
        <div><label>RX 正規化座標</label><div class="grid"><div class="bbox" style="{box}"></div></div>
        <p><strong>{html.escape(str(rx['class_name']))}</strong> · {rx['confidence']:.1%} <span class="pass">CRC PASS</span></p></div></div>
        <small>{html.escape(raw['payload_hex'])}</small></article>""")
    cpu = benchmark["cpu_metrics"]["total_ms"]["mean"]
    dpu = benchmark["dpu_metrics"]["total_ms"]["mean"]
    metrics = [
        ("CPU 整體延遲", f"{cpu:.2f} ms"),
        ("DPU 整體延遲", f"{dpu:.2f} ms"),
        ("加速倍率", f"{benchmark['application_speedup']:.2f}×"),
        ("實測 EVM", f"{report['application_evm_percent']:.2f}%"),
        ("實測 BER", f"{report['application_bit_errors']}/{report['application_bits']:,}"),
        ("唯一紀錄", f"{report['successful_rf_records']}/{report['records']}"),
    ]
    metric_html = "".join(f"<div><label>{k}</label><strong>{v}</strong></div>" for k, v in metrics)
    doc = f"""<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>RFSoC Edge AI · OFDM</title><style>
    *{{box-sizing:border-box}}body{{margin:0;background:#eef2f7;color:#162a40;font:16px system-ui,sans-serif}}main{{max-width:1240px;margin:auto;padding:32px 24px}}
    header{{background:#142d49;color:white;padding:28px;border-radius:12px}}h1{{margin:0 0 10px;font-size:clamp(24px,4vw,38px)}}h2{{margin:32px 0 12px}}
    .metrics{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:16px}}.metrics>div,article,.panel{{background:white;border:1px solid #d9e3ee;border-radius:10px;padding:18px}}
    label{{display:block;color:#52667b;font-size:13px;margin-bottom:8px}}.metrics strong{{font-size:25px}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px}}
    .split{{display:grid;grid-template-columns:1fr 1fr;gap:14px;align-items:start}}h3{{margin:0 0 12px;font-size:16px}}img{{max-width:100%;border-radius:6px;display:block}}.split img{{width:100%;height:146px;object-fit:contain;background:#15253b}}.grid{{height:146px;position:relative;background:repeating-linear-gradient(0deg,transparent 0,transparent 23px,#c9d8e7 24px),repeating-linear-gradient(90deg,#edf4fa 0,#edf4fa 23px,#c9d8e7 24px);border:1px solid #9aaec4}}.bbox{{position:absolute;border:2px solid #087e8b;background:#087e8b24}}.pass{{font-size:12px;color:#067351;background:#e8f8ee;padding:3px 6px;border-radius:4px}}small{{overflow-wrap:anywhere;color:#52667b}}.plots{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}a{{color:#155a98}}p{{line-height:1.55}}@media(max-width:680px){{.plots{{grid-template-columns:1fr}}}}
    </style><main><header><h1>RFSoC Edge AI + OFDM</h1><p>YOLO26 行人辨識 · ARM / FPGA DPU · 同映像天線迴路實測</p></header>
    <div class="metrics">{metric_html}</div><h2>交通辨識與 RF 接收</h2><p>左側為發送端原始影像，右側由實際接收的 16-byte metadata 重建框座標。接收端僅取得類別、信心值、序號和正規化框，影像無線傳送並未使用。</p><div class="cards">{''.join(cards)}</div>
    <h2>效能與訊號品質</h2><div class="plots"><div class="panel"><img src="{relative(comp/'latency_comparison.png',out)}" alt="ARM DPU latency comparison"></div><div class="panel"><img src="{relative(rf/'rf/application_constellation.png',out)}" alt="Application constellation"></div></div>
    <p>來源：相同六張影像、batch 1、各 100 次推論；RF 品質來自獨立六筆實板共存測試。<a href="{relative(rf/'receiver_display/index.html',out)}">獨立 RF 接收端紀錄</a> · <a href="{relative(rf/'coexist_demo_summary.json',out)}">RF 原始摘要</a> · <a href="{relative(comp/'comparison.json',out)}">效能原始摘要</a></p></main></html>"""
    (out / "index.html").write_text(doc)


if __name__ == "__main__":
    main()
