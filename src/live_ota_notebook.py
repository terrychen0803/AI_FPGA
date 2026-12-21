"""PYNQ Jupyter controls for the host Live OTA API reached through SSH forwarding."""
import base64
import html
import json
import threading
import time
import urllib.request
from pathlib import Path

import ipywidgets as W

API = 'http://127.0.0.1:8765'
IMAGES = ['bus.jpg', *(f'traffic_{i:02d}.jpg' for i in range(1, 6))]


class LivePanel:
    def __init__(self, assets):
        self.assets = Path(assets)
        self.closed = threading.Event()
        self.backend = W.Dropdown(options=[('ARM CPU','arm'),('FPGA DPU','dpu'),('Host GPU','gpu')], value='dpu',
                                  description='Inference', layout=W.Layout(width='230px'))
        self.image = W.Dropdown(options=IMAGES, description='Image', layout=W.Layout(width='225px'))
        self.count = W.Dropdown(options=[('1 image',1),('6 images',6),('30 images',30)], value=6,
                                description='Send', layout=W.Layout(width='210px'))
        self.init = W.Button(description='Initialize')
        self.start = W.Button(description='Start Live', button_style='success', icon='play', disabled=True)
        self.stop = W.Button(description='Stop', icon='stop', disabled=True)
        self.status = W.HTML('<b>Connecting to Live OTA service...</b>')
        self.progress = W.IntProgress(value=0, max=6, description='Delivered', layout=W.Layout(width='95%'))
        self.tx = W.HTML(layout=W.Layout(width='50%'))
        self.rx = W.HTML(layout=W.Layout(width='50%'))
        self.metrics = W.HTML()
        self.chart = W.HTML()
        self.panel = W.VBox([W.HTML('<h2>RFSoC Edge AI / OFDM · Live Demo</h2>'),
            W.HBox([self.backend,self.image,self.count,self.init,self.start,self.stop],layout=W.Layout(flex_flow='row wrap')),
            self.status,self.progress,W.HBox([self.tx,self.rx]),self.metrics,self.chart,
            W.HTML('<small>One RF session per batch. DAC turns off at completion.</small>')])
        self.init.on_click(self.initialize)
        self.start.on_click(self.start_job)
        self.stop.on_click(self.stop_job)
        self.image.observe(self.preview,names='value')
        self.preview()
        self.thread=threading.Thread(target=self.poll,daemon=True)
        self.thread.start()

    def request(self,path,body=None):
        req=urllib.request.Request(API+path,data=None if body is None else json.dumps(body).encode(),
                                   headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=50 if path=="/api/init" else 15) as response:
            return json.load(response)

    def preview(self,*_):
        self.show_tx(None,self.image.value)

    def show_tx(self,observation,name):
        img=base64.b64encode((self.assets/name).read_bytes()).decode()
        if observation:
            width,height=observation['image_size']
            boxes=[]
            for obj in observation['detections']:
                x1,y1,x2,y2=obj['bbox_xyxy']
                boxes.append(f'<rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" fill="none" stroke="#208080" stroke-width="3"/>')
            picture=f'<svg viewBox="0 0 {width} {height}" style="width:100%;height:290px"><image href="data:image/jpeg;base64,{img}" width="{width}" height="{height}"/>{"".join(boxes)}</svg>'
        else:
            picture=f'<img src="data:image/jpeg;base64,{img}" style="width:100%;height:290px;object-fit:contain">'
        self.tx.value=f'<div style="padding:12px;border:1px solid #dbe1e7;border-radius:8px"><h3>TX · YOLO26</h3>{picture}<p>{html.escape(name)} · {len(observation["detections"]) if observation else "—"} objects</p></div>'

    def show_rx(self,received,payload,group=None):
        objects=group['received_objects'] if group else ([received] if received else [])
        boxes=[]
        for item in objects:
            if not item['valid']:
                continue
            x1,y1,x2,y2=item['bbox_normalized']
            boxes.append(f'<rect x="{x1*100}" y="{y1*100}" width="{(x2-x1)*100}" height="{(y2-y1)*100}" stroke="#27845d" stroke-width=".5" fill="#27845d20"/>')
        picture=f'<svg viewBox="0 0 100 100" style="width:100%;height:230px;background:#f5f8fb;border:1px solid #dbe1e7"><defs><pattern id="grid-live" width="10" height="10" patternUnits="userSpaceOnUse"><path d="M 10 0 L 0 0 0 10" fill="none" stroke="#dce3ec" stroke-width=".3"/></pattern></defs><rect width="100" height="100" fill="url(#grid-live)"/>{"".join(boxes)}</svg>'
        label=f'{len(boxes)} objects' if group else html.escape(str(received.get('class_name') or 'No detection')) if received else '—'
        confidence=f"{received['confidence']:.1%}" if received else '—'
        self.rx.value=f'<div style="padding:12px;border:1px solid #dbe1e7;border-radius:8px"><h3>RX · OFDM</h3>{picture}<p><b>{label} · {confidence}</b> · CRC <b style="color:#27845d">{"PASS" if (group["success"] if group else received and received["crc_pass"]) else "—"}</b></p><small>{html.escape(payload or "")}</small></div>'

    def initialize(self,_):
        self.init.disabled=True
        try:
            state=self.request("/api/init",{})
            self.status.value=f'<b>{html.escape(state["message"])}</b>'
        except Exception as exc:
            self.status.value=f'<b>{html.escape(str(exc))}</b>'

    def start_job(self,_):
        self.start.disabled=True
        self.metrics.value=''
        self.chart.value=''
        self.show_rx(None,None)
        self.preview()
        try:
            self.request('/api/start',{'backend':self.backend.value,'image':self.image.value,'count':self.count.value})
        except Exception as exc:
            self.status.value=f'<b>Start error: {html.escape(str(exc))}</b>'
            self.start.disabled=False

    def stop_job(self,_):
        try:
            self.request('/api/stop',{})
        except Exception as exc:
            self.status.value=f'<b>Stop error: {html.escape(str(exc))}</b>'

    def poll(self):
        last=None
        while not self.closed.is_set():
            try:
                state=self.request('/api/status')
                active=state['status'] in ('initializing','checking','inference','preflight','rf','processing')
                ready=state.get('hardware_ready',False)
                self.init.disabled=active or ready
                self.init.description='Ready' if ready else 'Initialize'
                self.start.disabled=active or not ready
                self.stop.disabled=state['status']!='rf'
                for widget in (self.backend,self.image,self.count):
                    widget.disabled=active
                if state!=last:
                    self.status.value=f'<b>{html.escape(state["message"])}</b>'
                    self.progress.max=state.get('count',self.count.value)
                    self.progress.value=state.get('completed_records',0)
                    obs=state.get('observation')
                    if obs:
                        self.show_tx(obs,Path(obs['image']).name)
                    group=state.get('frames', [])[-1] if state.get('frames') else None
                    if group and 'received_objects' in group:
                        self.show_tx(group['observation'],Path(group['observation']['image']).name)
                        self.show_rx(group['received'],group['payload'],group)
                    elif 'latest_received' in state:
                        self.show_rx(state['latest_received'],state.get('latest_payload'))
                    result=state.get('result',{})
                    if result.get('metrics'):
                        self.show_tx(result['observation'],Path(result['observation']['image']).name)
                        if not group or 'received_objects' not in group:
                            self.show_rx(result['received'],result['payload'])
                        m=result['metrics'];timing=result['timing']
                        self.metrics.value=f'<table style="width:100%"><tr><th>Delivered</th><th>EVM</th><th>BER</th><th>Latency</th><th>RF Init</th></tr><tr><td>{result["records"]}/{result["transmitted"]}</td><td>{m["rms_evm_percent"]:.2f}%</td><td>{m["bit_errors"]}/{m["bits"]:,}</td><td>{timing["total_ms"]:.1f} ms</td><td>{result["rf_initializations"]}</td></tr></table>'
                        self.chart.value=f'<details><summary>Batch constellation</summary><img style="max-width:100%" src="{result["constellation"]}"></details>'
                    last=state
            except Exception:
                self.status.value='<b>Live service unavailable</b>'
                self.start.disabled=True
            self.closed.wait(.7)
