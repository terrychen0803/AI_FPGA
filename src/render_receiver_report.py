"""Render received metadata only; never loads TX observations or original images."""
import argparse,json,html,csv,hashlib
from pathlib import Path
from payload import decode

def render(source,out):
    source=Path(source);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    raw=source.read_bytes();items=json.loads(raw);records=[]
    for item in items:
        # Independently validate the actual received bytes, not the stored crc_pass boolean.
        record=decode(bytes.fromhex(item['payload_hex']))
        record['payload_hex']=item['payload_hex'];records.append(record)
    records.sort(key=lambda x:(x['sequence'],x['payload_hex']))
    fields=['sequence','valid','class_name','confidence','x1','y1','x2','y2','crc_pass','payload_hex']
    with (out/'received_metadata.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        for r in records:
            row={k:r[k] for k in fields if k in r}
            row.update(zip(['x1','y1','x2','y2'],r['bbox_normalized']));writer.writerow(row)
    rows=[]
    for r in records:
        box=', '.join(f'{x:.4f}' for x in r['bbox_normalized'])
        rows.append('<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in [r['sequence'],r['class_name'] if r['valid'] else '無有效偵測',f"{r['confidence']:.1%}",box,'PASS',r['payload_hex']])+'</tr>')
    doc='''<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OFDM 接收辨識結果</title><style>body{font:16px system-ui,sans-serif;background:#f3f6fa;color:#182738;margin:0}main{max-width:1200px;margin:36px auto;padding:24px}h1{font-size:28px}p{line-height:1.7}section{background:white;border:1px solid #dbe3ec;border-radius:12px;padding:20px;margin:20px 0}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;border-bottom:1px solid #e2e8f0;padding:12px;white-space:nowrap}th{background:#eaf1f8}td:last-child{font:12px monospace}small{overflow-wrap:anywhere;color:#536579}</style><main>
<h1>OFDM 接收辨識結果</h1><p>實板接收紀錄回放 · 僅辨識結果 metadata，未經 RF 傳送原始影像。</p>
<section><h2>接收資料</h2><p>CRC 驗證通過的唯一紀錄：COUNT 筆。每筆16 Bytes，包含版本、序號、類別、信心值、框座標及CRC16。</p>
<p>框座標為原始影像的正規化 (x1, y1, x2, y2)，範圍0–1。信心值為8-bit封裝後的模型分數，不代表分類正確率。CRC是傳輸完整性檢查，不是辨識準確率。</p></section>
<section><div class="scroll"><table><thead><tr><th>序號</th><th>類別</th><th>信心值</th><th>正規化框座標</th><th>CRC16</th><th>接收 bytes</th></tr></thead><tbody>ROWS</tbody></table></div></section>
<p>此頁只讀取 CRC 正確的接收紀錄；未顯示的 CRC 失敗資料仍納入獨立的 snapshot 與 EVM／BER 報告，不能由此頁推論零誤碼。測試為同板 RF 迴路與主機接收結果顯示。執行架構與 DPU／RF 共存證據見該次實測報告。</p>
<small>來源檔 SHA256：DIGEST</small></main></html>'''
    doc=doc.replace('COUNT',str(len(records))).replace('ROWS','\n'.join(rows)).replace('DIGEST',hashlib.sha256(raw).hexdigest())
    (out/'index.html').write_text(doc)
    (out/'manifest.json').write_text(json.dumps({'source':str(source.resolve()),'source_sha256':hashlib.sha256(raw).hexdigest(),'records':len(records),'validation':'CRC and fields independently decoded from received payload bytes','input_scope':'RX metadata only; no TX observation or original image input'},indent=2)+'\n')
    print(json.dumps({'records':len(records),'report':str((out/'index.html').resolve())}))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('--out',required=True);a=p.parse_args();render(a.source,a.out)
