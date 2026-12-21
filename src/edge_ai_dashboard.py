"""Jupyter dashboard for the RFSoC YOLO26 + OFDM demo.

Visual style follows York0104/ota-demo (host/dashboard.py). The dashboard only talks to
the live OTA service on the host through the SSH reverse tunnel; it never touches the
FPGA from the notebook kernel.
"""
import base64
import html
import io
import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import ipywidgets as W

API = 'http://127.0.0.1:8765'
IMAGES = ['bus.jpg', *(f'traffic_{i:02d}.jpg' for i in range(1, 6))]
BUSY = ('initializing', 'checking', 'inference', 'preflight', 'rf', 'processing')
BACKENDS = {'arm': 'ARM CPU · FP32', 'dpu': 'FPGA DPU · INT8', 'gpu': 'Host GPU · FP32'}
C_MAIN, C_TX, C_RX, C_IQ, C_FAIL = '#208080', '#4B5563', '#15803D', '#2563A6', '#B91C1C'
C_BACK = {'arm': '#D97706', 'dpu': '#208080', 'gpu': '#2563A6'}
FILM = 30
FRAME_S = .5                                    # time each new image stays on screen while following
FONT = "Inter, 'Liberation Sans', 'Noto Sans TC', Arial, sans-serif"
LEVELS = (-7772, -2591, 2591, 7772)
CSS = f"""<style>
.tb {{ font-family: {FONT}; color: #1F2937; line-height: 1.45; }}
.tb-h1 {{ font-size: 24px; font-weight: 700; letter-spacing: -.2px; line-height: 1.25; }}
.tb-h2 {{ font-size: 18px; font-weight: 600; margin: 0 0 6px 0; }}
.tb-sub {{ font-size: 14px; color: #4B5563; }}
.tb-card {{ background: #FFF; border: 1px solid #E5E7EB; border-radius: 8px; padding: 10px 14px; box-sizing: border-box; }}
.tb-chip {{ display: inline-block; font-size: 13px; padding: 2px 10px; border-radius: 999px; margin: 0 6px 4px 0;
           border: 1px solid #D1D5DB; color: #374151; background: #F9FAFB; }}
.tb-fill {{ color: #FFF; border-color: transparent; font-weight: 600; }}
.tb-kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; margin: 4px 0; }}
.tb-kpi {{ background: #F8FAFC; border: 1px solid #E5E7EB; border-radius: 8px; padding: 10px 14px; box-sizing: border-box; }}
.tb-kpi-l {{ font-size: 13px; color: #6B7280; }}
.tb-kpi-v {{ font-size: 32px; font-weight: 700; line-height: 1.2; white-space: nowrap; }}
.tb-kpi-u {{ font-size: 14px; font-weight: 500; color: #6B7280; margin-left: 3px; }}
.tb-kpi-n, .tb-note {{ font-size: 12px; color: #6B7280; }}
.tb-colhead {{ font-size: 14px; font-weight: 600; padding: 6px 0 4px 0; border-top: 3px solid; }}
.tb .tb-pic {{ width: 100% !important; height: 330px !important; max-width: none !important; margin: 0 !important; display: block; background: #F3F4F6; border-radius: 4px; }}
.tb-cap {{ font-size: 13px; color: #4B5563; padding-top: 4px; }}
.tb-brand {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px 16px; padding: 0 0 8px 0; margin: 0 0 6px 0;
             border-bottom: 2px solid {C_MAIN}; }}
.tb-arch {{ border-bottom: 1px solid #E5E7EB; padding: 9px 0; }}
.tb-arch:last-child {{ border-bottom: 0; }}
.tb-arch-k {{ font-size: 11px; color: #6B7280; letter-spacing: .6px; text-transform: uppercase; }}
.tb-arch-v {{ font-size: 17px; font-weight: 600; }}
.tb-arch-n {{ font-size: 13px; color: #4B5563; }}
.tb-bar {{ display: flex; height: 10px; border-radius: 5px; background: #E5E7EB; overflow: hidden; margin: 6px 0; }}
.tb-bar div {{ height: 100%; }}
.tb-line {{ display: flex; justify-content: space-between; flex-wrap: wrap; gap: 4px 16px; font-size: 15px; }}
.tb table.tb-table {{ width: 100%; border-collapse: collapse; border: 0; }}
.tb table.tb-table td, .tb table.tb-table th {{ padding: 6px 12px 6px 0; font-size: 13px; text-align: left; border: 0;
             border-bottom: 1px solid #E5E7EB; background: #FFF; }}
.tb-raw {{ font: 12px/1.6 ui-monospace, monospace; background: #F8FAFC; padding: 8px 12px; max-height: 180px; overflow: auto; }}
.tb-take {{ background: #F8FAFC; border-left: 3px solid {C_MAIN}; padding: 8px 12px; font-size: 14px; }}
.tb-film {{ padding: 54px 0 0 0 !important; background-color: #E5E7EB !important; background-size: 100% 54px !important;
            background-position: top !important; background-repeat: no-repeat !important; border: 0 !important; border-radius: 4px;
            border-bottom: 4px solid #D1D5DB !important; font-size: 11px !important; line-height: 18px !important; color: #1F2937 !important; }}
.lm-TabBar-tab, .p-TabBar-tab {{ font-family: {FONT}; font-size: 15px !important; min-height: 34px !important; line-height: 34px !important; }}
.widget-tab > .p-TabBar .p-TabBar-tab {{ flex: 0 1 160px !important; }}
.widget-tab > .p-TabBar .p-mod-current:before, .widget-tab > .lm-TabBar .lm-mod-current:before {{ background: {C_MAIN} !important; }}
.widget-button.mod-success {{ background-color: {C_MAIN} !important; }}
.widget-toggle-buttons .mod-active, .widget-toggle-button.mod-active {{ background: #D7ECEB !important; color: #145E5E !important; box-shadow: none !important; }}
.widget-html, .widget-html-content {{ overflow: hidden !important; line-height: 1.45 !important; }}
.widget-box, .widget-gridbox, .widget-vbox, .widget-hbox, .widget-tab-contents {{ overflow: visible !important; }}
.code_cell:has(.tb-root) .output_subarea {{ max-width: 100% !important; flex: 1 1 100% !important; }}
.p-TabBar-tabLabel, .lm-TabBar-tabLabel {{ line-height: 32px !important; }}
#notebook-container {{ width: 98% !important; max-width: 1640px; }}
.code_cell:has(.tb-root) > .input, .code_cell:has(.tb-root) .out_prompt_overlay, .code_cell:has(.tb-root) .prompt {{ display: none !important; }}
.output_scroll:has(.tb-root) {{ height: auto !important; box-shadow: none !important; }}
</style>"""


def esc(value):
    return html.escape(str(value))


def uri(path):
    kind = 'png' if path.suffix == '.png' else 'jpeg'
    return f'data:image/{kind};base64,' + base64.b64encode(path.read_bytes()).decode()


def chip(text, color):
    return f"<span class='tb-chip tb-fill' style='background:{color}'>{esc(text)}</span>"


def kpi(label, value, unit='', note='', color='#1F2937'):
    return (f"<div class='tb-kpi'><div class='tb-kpi-l'>{label}</div><div class='tb-kpi-v' style='color:{color}'>{value}"
            f"<span class='tb-kpi-u'>{unit}</span></div><div class='tb-kpi-n'>{note}</div></div>")


def kpis(*cards):
    return "<div class='tb tb-kpis'>" + ''.join(cards) + '</div>'


def panel(title, body, caption, color):
    return (f"<div class='tb'><div class='tb-colhead' style='border-color:{color};color:{color}'>{title}</div>"
            f"{body}<div class='tb-cap'>{caption}</div></div>")


def card(title, body, note=''):
    head = W.HTML(f"<div class='tb'><div class='tb-h2' style='margin:0'>{title}</div><div class='tb-note'>{note}</div></div>")
    return W.VBox([head, body], layout=W.Layout(border='1px solid #E5E7EB', padding='10px 14px', min_width='0'))


def fold(title, *children):
    a = W.Accordion([W.VBox(list(children))])
    a.set_title(0, title)
    a.selected_index = None
    return a


def row(*children, **kw):
    return W.HBox(list(children), layout=W.Layout(flex_flow='row wrap', align_items='center', grid_gap='10px', **kw))


def grid(columns, *children):
    return W.GridBox(list(children), layout=W.Layout(
        grid_template_columns=f'repeat({columns}, minmax(0, 1fr))', grid_gap='14px', width='100%'))


def figure(draw, size=(6.4, 3.3), cache=None):
    if cache and cache.exists():
        return f"<img style='width:100%;margin:0' src='{uri(cache)}'>"
    import matplotlib                                 # slow to import on the board, so only when a chart is drawn
    from matplotlib.figure import Figure
    matplotlib.rcParams.update({
        'font.family': 'sans-serif', 'font.sans-serif': ['Liberation Sans', 'DejaVu Sans'], 'font.size': 10,
        'axes.titlesize': 11, 'axes.edgecolor': '#9AA3AF', 'axes.linewidth': .8, 'axes.spines.top': False,
        'axes.spines.right': False, 'grid.color': '#E5E7EB', 'grid.linewidth': .8, 'lines.linewidth': 1.8})
    fig = Figure(figsize=size)
    ax = fig.subplots()
    draw(ax)
    fig.tight_layout()
    data = io.BytesIO()
    fig.savefig(data, format='png', dpi=110)
    if cache:
        cache.write_bytes(data.getvalue())
    return f"<img style='width:100%;margin:0' src='data:image/png;base64,{base64.b64encode(data.getvalue()).decode()}'>"


def empty(text):
    return (f"<div class='tb-pic' style='display:flex;align-items:center;justify-content:center;color:#6B7280'>{text}</div>")


def constellation(points):
    dots = ''.join(f'M{i} {-q}h1' for i, q in points if abs(i) < 11000 and abs(q) < 11000)
    ideal = ''.join(f'M{i - 330} {q}h660M{i} {q - 330}v660' for i in LEVELS for q in LEVELS)
    return ("<svg class='tb-pic' viewBox='-11500 -11500 23000 23000'>"
            "<rect x='-11000' y='-11000' width='22000' height='22000' fill='#FFF' stroke='#D1D5DB' stroke-width='60'/>"
            "<path d='M-11000 0H11000M0 -11000V11000' stroke='#D1D5DB' stroke-width='60'/>"
            f"<path d='{dots}' stroke='{C_IQ}' stroke-width='190' stroke-linecap='round' stroke-opacity='.4' fill='none'/>"
            f"<path d='{ideal}' stroke='{C_FAIL}' stroke-width='90' fill='none'/></svg>")


class Film:
    """Thumbnail strip. One style block draws every button, because widgets are slow to create on the board."""
    def __init__(self, dash, tag, count, click):
        self.dash, self.tag, self.seen = dash, tag, None
        layout, style = W.Layout(flex='1 1 60px', height='76px', min_width='24px', max_width='150px', margin='0'), W.ButtonStyle()
        self.buttons, self.css = [], W.HTML(layout=W.Layout(height='0', margin='0'))
        for i in range(count):
            b = W.Button(description=str(i + 1), layout=layout, style=style)
            b.add_class('tb-film')
            b.add_class(f'tb-film-{tag}-{i}')
            b.on_click(lambda _, i=i: click(i))
            self.buttons.append(b)
        self.ui = W.VBox([self.css, W.HBox(self.buttons, layout=W.Layout(width='100%', grid_gap='5px', padding='3px'))])

    def show(self, items, selected):
        """items: list of (image name, ok or None while pending)."""
        if (items, selected) == self.seen:
            return
        self.seen = (list(items), selected)
        rules = f".tb-film-{self.tag}-{len(items) - 1} ~ .tb-film {{display:none}}" if items else ''
        if not items:
            rules = ''.join(f".tb-film-{self.tag}-{i}{{display:none}}" for i in range(len(self.buttons)))
        for name in {n for n, _ in items}:
            chosen = ','.join(f'.tb-film-{self.tag}-{i}' for i, (n, _) in enumerate(items) if n == name)
            rules += f"{chosen}{{background-image:url({self.dash.thumb(name)}) !important}}"
        for i, (_, ok) in enumerate(items):
            color = '#D1D5DB' if ok is None else C_RX if ok else C_FAIL
            rules += f".tb-film-{self.tag}-{i}{{border-bottom-color:{color} !important;{'opacity:.4;' if ok is None else ''}}}"
        if selected >= 0:
            rules += f".tb-film-{self.tag}-{selected}{{outline:3px solid #2563EB !important}}"
        self.css.value = f'<style>{rules}</style>'


class Dashboard:
    def __init__(self, assets='assets'):
        self.assets = Path(assets)
        self.closed, self.wake = threading.Event(), threading.Event()
        self.lock = threading.RLock()
        self.uris, self.thumbs = {}, {}
        self.bench = self.load('benchmarks.json')
        self.state, self.job, self.shown, self.shown_at, self.result_job = {}, None, None, 0., None
        self.online, self.pending, self.stopping = None, None, None
        self.build()
        self.preview()
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    # ---- helpers
    def load(self, name):
        return json.loads((self.assets / name).read_text())

    def image(self, name):
        if name not in self.uris:
            self.uris[name] = uri(self.assets / name)
        return self.uris[name]

    def size(self, obs):
        if not obs.get('image_size'):
            from PIL import Image
            with Image.open(self.assets / Path(obs['image']).name) as image:
                obs['image_size'] = list(image.size)
        return obs['image_size']

    def thumb(self, name):
        if name not in self.thumbs:
            from PIL import Image
            data = io.BytesIO()
            Image.open(self.assets / name).convert('RGB').resize((150, 84)).save(data, format='JPEG', quality=75)
            self.thumbs[name] = 'data:image/jpeg;base64,' + base64.b64encode(data.getvalue()).decode()
        return self.thumbs[name]

    def api(self, path, body=None, timeout=15):
        req = urllib.request.Request(API + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(json.loads(exc.read() or b'{}').get('error', str(exc))) from None

    def tx_picture(self, name, size=None, detections=(), color='#22D3B6'):
        if not size:
            return f"<img class='tb-pic' style='object-fit:contain;margin:0' src='{self.image(name)}'>"
        w, h = size
        t = max(w, h) / 300
        boxes = ''.join(
            f"<rect x='{x1:.1f}' y='{y1:.1f}' width='{x2 - x1:.1f}' height='{y2 - y1:.1f}' fill='none' stroke='{color}' stroke-width='{t:.1f}'>"
            f"<title>{esc(d['class_name'])} {d['confidence']:.0%}</title></rect>"
            for d in detections for x1, y1, x2, y2 in [d['bbox_xyxy']])
        return f"<svg class='tb-pic' viewBox='0 0 {w} {h}'><image href='{self.image(name)}' width='{w}' height='{h}'/>{boxes}</svg>"

    def rx_picture(self, size, objects):
        """Drawn only from decoded payload bytes, on an empty canvas of the source aspect ratio."""
        w, h = size
        t = max(w, h) / 300
        lines = ''.join(f'M{w * k / 10:.1f} 0V{h}M0 {h * k / 10:.1f}H{w}' for k in range(1, 10))
        boxes = ''.join(
            f"<rect x='{x1 * w:.1f}' y='{y1 * h:.1f}' width='{(x2 - x1) * w:.1f}' height='{(y2 - y1) * h:.1f}' fill='{C_RX}' "
            f"fill-opacity='.13' stroke='{C_RX}' stroke-width='{t:.1f}'><title>{esc(o['class_name'])} {o['confidence']:.1%}</title></rect>"
            for o in objects if o['valid'] for x1, y1, x2, y2 in [o['bbox_normalized']])
        return (f"<svg class='tb-pic' viewBox='0 0 {w} {h}'><rect width='{w}' height='{h}' fill='#FFF'/>"
                f"<path d='{lines}' stroke='#E5E7EB' stroke-width='{t / 3:.2f}'/>{boxes}"
                f"<rect width='{w}' height='{h}' fill='none' stroke='#D1D5DB' stroke-width='{t:.1f}'/></svg>")

    # ---- layout
    def build(self):
        self.header, self.message = W.HTML(), W.HTML()
        self.init_b = W.Button(description='Initialize Hardware', icon='power-off', button_style='info', layout=W.Layout(width='190px', height='36px'))
        self.stop_h = W.Button(description='Stop', icon='stop', button_style='danger', layout=W.Layout(width='110px', height='36px'))
        brand = ("<div class='tb tb-root tb-brand'><div>"
                 "<div class='tb-h1'>RFSoC Edge AI Traffic Detection over OFDM</div>"
                 "<div class='tb-sub'>YOLO26 on FPGA DPU · 16-byte detection records · 500 MHz over-the-air link</div></div></div>")
        top = W.VBox([W.HTML(brand), row(self.header, self.init_b, self.stop_h), self.message], layout=W.Layout(margin='0 0 8px 0'))
        self.tabs = W.Tab([self.hardware_tab(), self.live_tab(), self.recorded_tab(), self.comparison_tab(), self.analysis_tab()])
        for i, title in enumerate(('Hardware', 'Live Demo', 'Recorded OTA', 'Comparison', 'Analysis')):
            self.tabs.set_title(i, title)
        self.tabs.selected_index = 1
        self.ui = W.VBox([W.HTML(CSS), top, self.tabs], layout=W.Layout(width='100%', max_width='1560px', margin='0 auto'))
        self.init_b.on_click(self.initialize)
        self.stop_h.on_click(self.stop)

    def hardware_tab(self):
        b = self.bench['build']

        def box(x, y, w, title, sub, color):
            return (f"<rect x='{x}' y='{y}' width='{w}' height='62' rx='6' fill='#FFF' stroke='{color}' stroke-width='1.6'/>"
                    f"<text x='{x + w / 2}' y='{y + 27}' text-anchor='middle' font-size='15' font-weight='600' fill='#1F2937'>{title}</text>"
                    f"<text x='{x + w / 2}' y='{y + 47}' text-anchor='middle' font-size='12' fill='#6B7280'>{sub}</text>")

        def zone(y, h, title, color, fill):
            return (f"<rect x='10' y='{y}' width='880' height='{h}' rx='8' fill='{fill}' stroke='{color}' stroke-opacity='.35'/>"
                    f"<text x='24' y='{y + 21}' font-size='12' font-weight='600' letter-spacing='.6' fill='{color}'>{title}</text>")
        arrow = lambda d: f"<path d='{d}' stroke='#4B5563' stroke-width='1.6' fill='none' marker-end='url(#tb-ar)'/>"
        diagram = ("<svg viewBox='0 0 900 400' style='width:100%;display:block' font-family='Inter,Liberation Sans,Arial,sans-serif'>"
                   "<defs><marker id='tb-ar' viewBox='0 0 8 8' refX='7' refY='4' markerWidth='7' markerHeight='7' orient='auto'>"
                   "<path d='M0 0L8 4L0 8z' fill='#4B5563'/></marker></defs>"
                   + zone(8, 108, 'ARM · PS', '#B45309', '#FFFBEB') + zone(132, 108, 'FPGA · PL', C_MAIN, '#F0F9F8')
                   + zone(256, 136, 'RF AND HOST', C_IQ, '#F5F8FD')
                   + box(40, 42, 170, 'Preprocess', '640 × 640 input', '#D97706') + box(250, 42, 170, 'Postprocess', 'person boxes', '#D97706')
                   + box(460, 42, 190, '16-byte records', 'one per object + CRC16', '#D97706') + box(690, 42, 180, 'Record decode', 'pilot lock + CRC check', '#D97706')
                   + box(110, 166, 190, 'DPU · YOLO26', f"INT8 · {b['dpu_mhz']} / {b['dsp_mhz']} MHz", C_MAIN)
                   + box(460, 166, 190, 'TX FIFO + OFDM TX', '16-QAM · 128 slots', C_MAIN) + box(690, 166, 180, 'OFDM RX + DMA', 'EQ stream to DDR', C_MAIN)
                   + box(460, 306, 190, 'DAC B → antenna', '500 MHz', C_IQ) + box(690, 306, 180, 'antenna → ADC C', '500 MHz', C_IQ)
                   + box(110, 306, 190, 'Host + Jupyter', 'metrics and display', C_IQ)
                   + arrow('M150 104V164') + arrow('M270 166V106') + arrow('M420 73H458') + arrow('M555 104V164')
                   + arrow('M555 228V304') + arrow('M650 337H688') + arrow('M780 306V230') + arrow('M780 166V106') + '</svg>')
        arch = "<div class='tb tb-card' style='height:100%'><div class='tb-h2'>Computing Architecture</div>" + ''.join(
            f"<div class='tb-arch'><div class='tb-arch-k'>{k}</div><div class='tb-arch-v'>{v}</div><div class='tb-arch-n'>{n}</div></div>"
            for k, v, n in (('FPGA · PL', 'DPU + OFDM PHY', 'One bitstream · TX FIFO · RX DMA'),
                            ('ARM · PS', 'System Control', 'Pre / postprocessing · CRC records · RF guard'),
                            ('Host', 'Verification', 'IFFT preflight · EVM / BER · optional GPU inference'),
                            ('Wireless', '500 MHz', 'Single board · DAC B → antenna → ADC C'))) + '</div>'
        bars = ''.join(
            f"<tr><td style='white-space:nowrap'>{n}</td><td style='width:55%'><div class='tb-bar' style='margin:0'><div style='width:{100 * u / t:.1f}%;"
            f"background:{C_MAIN}'></div></div></td><td style='text-align:right;white-space:nowrap'>{u:,} / {t:,}</td>"
            f"<td style='text-align:right'><b>{100 * u / t:.1f}%</b></td></tr>" for n, u, t in b['resources'])
        specs = ''.join(f'<tr><td>{k}</td><td>{v}</td></tr>' for k, v in (
            ('Board', 'RFSoC 4x2 · ZU48DR'), ('Model', 'YOLO26 person detector · 640 × 640'),
            ('DPU', f"DPUCZDX8G · one CU · {b['dpu_mhz']} / {b['dsp_mhz']} MHz"), ('Record', '16 bytes: image and object index, class, confidence, box, CRC16'),
            ('PHY', '16-QAM OFDM · pilot channel estimation · fixed PRBS7 whitening'), ('Transport', '128-slot TX FIFO · continuous RX DMA on HP1'),
            ('DPU memory', 'HP0 / HP2 / HP3'), ('RF', '500 MHz · DAC B → ADC C · off after every batch')))
        return W.VBox([
            W.GridBox([card('Hardware Architecture', W.HTML(diagram), 'Detection and wireless link share one FPGA image'), W.HTML(arch)],
                      layout=W.Layout(grid_template_columns='minmax(0, 68fr) minmax(0, 32fr)', grid_gap='14px', width='100%')),
            W.HTML(kpis(kpi('DPU Clock', b['dpu_mhz'], 'MHz', f"DSP {b['dsp_mhz']} MHz"),
                        kpi('Setup Slack', f"+{b['wns']:.3f}", 'ns', 'routed, all constraints met'),
                        kpi('Hold Slack', f"+{b['whs']:.3f}", 'ns', 'routed, all constraints met'),
                        kpi('Hardware Integration', 'Unified', '', 'DPU + OFDM PHY in one bitstream'))),
            card('FPGA Resource Utilization', W.HTML(f"<div class='tb'><table class='tb-table'>{bars}</table></div>"), 'Whole design, routed'),
            fold('Technical Specifications', W.HTML(f"<div class='tb'><table class='tb-table'>{specs}</table></div>"))],
            layout=W.Layout(grid_gap='12px'))

    def live_tab(self):
        self.backend = W.ToggleButtons(options=[('FPGA DPU', 'dpu'), ('ARM CPU', 'arm'), ('Host GPU', 'gpu')], value='dpu', style=dict(button_width='100px'))
        self.first = W.Dropdown(options=IMAGES, description='First image', layout=W.Layout(width='240px'))
        self.count = W.Dropdown(options=[('1 image', 1), ('6 images', 6), ('30 images', 30)], value=6, description='Send', style=dict(description_width='40px'),
                                layout=W.Layout(width='160px'))
        self.start_b = W.Button(description='Start Live', icon='play', button_style='success', layout=W.Layout(width='150px', height='36px'))
        self.stop_b = W.Button(description='Stop', icon='stop', layout=W.Layout(width='100px', height='36px'))
        self.bar, self.tx, self.rx, self.iq, self.live_kpi, self.raw, self.detail = (W.HTML() for _ in range(7))
        self.follow = W.ToggleButton(value=True, description='Following latest', layout=W.Layout(width='150px', height='32px'),
                                     tooltip='Show each new image as it arrives; turns off while you browse')
        self.position = W.HTML()
        small = W.Layout(width='46px', height='32px')
        self.live_prev, self.live_next = W.Button(icon='chevron-left', layout=small), W.Button(icon='chevron-right', layout=small)
        self.live_prev.on_click(lambda _: self.pick((self.shown or 0) - 1))
        self.live_next.on_click(lambda _: self.pick((-1 if self.shown is None else self.shown) + 1))
        self.to_analysis = W.Button(description='View Analysis', icon='bar-chart', layout=W.Layout(width='150px', height='32px'))
        self.to_analysis.on_click(lambda _: setattr(self.tabs, 'selected_index', 4))
        self.film = Film(self, 'live', FILM, self.pick)
        self.start_b.on_click(self.start)
        self.stop_b.on_click(self.stop)
        self.first.observe(self.preview, names='value')
        self.follow.observe(self.follow_changed, names='value')
        controls = W.VBox([row(self.backend, self.first, self.count, self.start_b, self.stop_b), self.bar],
                          layout=W.Layout(border='1px solid #E5E7EB', padding='10px 14px'))
        return W.VBox([controls, grid(3, self.tx, self.rx, self.iq), row(self.live_prev, self.live_next, self.follow, self.to_analysis, self.position), self.film.ui, self.live_kpi,
                       fold('Session details', self.detail, self.raw)], layout=W.Layout(grid_gap='8px'))

    def recorded_tab(self):
        observations = {o['sequence']: o for o in self.load('observations.json')}
        self.records = [(observations[r['sequence']], r) for r in self.load('received_records.json')]
        summary, stats = self.load('coexist_demo_summary.json'), self.load('snapshot_decode_statistics.json')
        self.rec_tx, self.rec_rx, self.rec_pos = W.HTML(), W.HTML(), W.HTML()
        small = W.Layout(width='46px', height='34px')
        previous, following = W.Button(icon='chevron-left', layout=small), W.Button(icon='chevron-right', layout=small)
        self.rec_play = W.ToggleButton(icon='play', layout=W.Layout(width='60px', height='34px'), tooltip='Play / Pause')
        self.rec_index = W.IntSlider(min=1, max=len(self.records), readout=False, layout=W.Layout(flex='1 1 200px'))
        self.rec_film = Film(self, 'rec', len(self.records), lambda i: setattr(self.rec_index, 'value', i + 1))
        step = lambda k: setattr(self.rec_index, 'value', (self.rec_index.value - 1 + k) % len(self.records) + 1)
        self.rec_step, self.rec_at = step, 0.
        previous.on_click(lambda _: step(-1))
        following.on_click(lambda _: step(1))
        self.rec_index.observe(lambda _: self.show_record(), names='value')
        self.show_record()
        return W.VBox([
            W.HTML(f"<div class='tb'>{chip('RECORDED OTA', '#1D4ED8')}<span class='tb-note'>Measured on the earlier 250 MHz image with snapshot capture · "
                   "one record per image · no RF is sent from this tab</span></div>"),
            grid(2, self.rec_tx, self.rec_rx),
            W.HBox([previous, self.rec_play, following, self.rec_index, self.rec_pos],
                   layout=W.Layout(align_items='center', grid_gap='8px', border='1px solid #E5E7EB', padding='6px 12px')),
            self.rec_film.ui,
            W.HTML(kpis(kpi('Unique Records', f"{summary['successful_rf_records']}/{summary['records']}", '', 'received exactly', C_RX),
                        kpi('CRC and Payload Match', f"{stats['matched_expected_records']}/{stats['attempted_data_symbols']}", '', 'repeated data symbols'),
                        kpi('Payload EVM', f"{summary['application_evm_percent']:.2f}", '%', 'RMS'),
                        kpi('Payload Bit Errors', summary['application_bit_errors'], '', f"of {summary['application_bits']:,} bits")))],
            layout=W.Layout(grid_gap='8px'))

    def comparison_tab(self):
        m = {k: self.bench[k]['metrics'] for k in BACKENDS}
        base = m['arm']['total_ms']['mean']
        self.cmp_pick = W.ToggleButtons(options=[(n.split('.')[0].replace('_', ' '), n) for n in IMAGES], style=dict(button_width='100px'))
        self.cmp_view = {k: W.HTML() for k in BACKENDS}
        self.cmp_pick.observe(lambda _: self.show_comparison(), names='value')
        self.show_comparison()

        def stages(ax):
            left = [0.] * 3
            names = [BACKENDS[k] for k in BACKENDS]
            for key, label, color in (('preprocess_ms', 'Preprocess', '#CBD5E1'), ('inference_call_ms', 'Inference', C_MAIN), ('postprocess_ms', 'Postprocess', '#D97706')):
                values = [m[k][key]['mean'] for k in BACKENDS]
                ax.barh(names, values, left=left, color=color, label=label, height=.55)
                left = [a + v for a, v in zip(left, values)]
            for i, total in enumerate(left):
                ax.text(total + 8, i, f'{total:.1f} ms', va='center')
            ax.set(xlabel='Mean latency per image (ms)', xlim=(0, max(left) * 1.17))
            ax.invert_yaxis()
            ax.legend(frameon=False, loc='lower right')

        def jitter(ax):
            for k in BACKENDS:
                ax.plot(self.bench[k]['total_ms'], color=C_BACK[k], lw=1.3, label=BACKENDS[k])
            ax.set(yscale='log', xlabel='Run', ylabel='Latency (ms, log scale)')
            ax.grid(axis='y')
            ax.legend(frameon=False, ncol=3, loc='upper center', bbox_to_anchor=(.5, 1.16))
        return W.VBox([
            W.HTML(kpis(*(kpi(BACKENDS[k], f"{m[k]['total_ms']['mean']:.1f}", 'ms',
                              f"{base / m[k]['total_ms']['mean']:.1f}× vs ARM · P95 {m[k]['total_ms']['p95']:.1f} ms · {self.bench[k]['fps']:.1f} FPS", C_BACK[k])
                          for k in BACKENDS))),
            self.cmp_pick, grid(3, *self.cmp_view.values()),
            grid(2, card('Latency Breakdown', W.HTML(figure(stages, cache=self.assets / 'chart_stages.png')), 'Pre / postprocessing runs on the CPU for every backend'),
                 card('Latency per Run', W.HTML(figure(jitter, cache=self.assets / 'chart_runs.png')), '100 consecutive runs')),
            W.HTML("<div class='tb tb-note'>100 runs per backend, batch 1, same six images. The DPU was measured on the earlier 250 MHz image; the board now runs it at "
                   f"{self.bench['build']['dpu_mhz']} MHz. INT8 and FP32 differ in precision, so detection counts can differ; accuracy (mAP) was not measured. "
                   "GPU time excludes moving images from the board.</div>")], layout=W.Layout(grid_gap='10px'))

    def analysis_tab(self):
        self.an_head, self.an_kpi, self.an_iq, self.an_errors, self.an_objects, self.an_link = (W.HTML() for _ in range(6))
        for w in (self.an_iq, self.an_errors, self.an_objects, self.an_link):
            w.value = "<div class='tb tb-note'>Shown when a live batch completes.</div>"
        return W.VBox([self.an_head, self.an_kpi, grid(
            2, card('Batch Constellation', self.an_iq, 'Equalized 16-QAM payload symbols and error magnitude'),
            card('EVM per Record', self.an_errors, 'Payload EVM (%) of each transmitted record'),
            card('Objects per Image', self.an_objects, 'Detected at TX and recovered at RX'),
            card('Session Timing', self.an_link, 'From Start Live to the verified result'))], layout=W.Layout(grid_gap='10px'))

    # ---- static views
    def preview(self, *_):
        if self.state.get('status') in BUSY:
            return
        self.tx.value = panel('TX · YOLO26 detection', self.tx_picture(self.first.value), esc(self.first.value), C_TX)
        self.rx.value = panel('RX · Decoded from OFDM', empty('No image received yet'), 'Boxes are redrawn from the received bytes', C_RX)
        self.iq.value = panel('Received constellation', empty('No signal yet'), 'Measured 16-QAM symbols', C_IQ)

    def show_record(self):
        i = self.rec_index.value - 1
        obs, received = self.records[i]
        name, size = Path(obs['image']).name, self.size(obs)
        self.rec_tx.value = panel('TX · YOLO26 detection', self.tx_picture(name, size, obs['detections']), f"{esc(name)} · {len(obs['detections'])} objects detected", C_TX)
        self.rec_rx.value = panel('RX · Decoded from OFDM', self.rx_picture(size, [received]),
                                  f"{esc(received['class_name'])} · {received['confidence']:.1%} · CRC {'PASS' if received['crc_pass'] else 'FAIL'} · highest-confidence object only", C_RX)
        self.rec_pos.value = f"<div class='tb'>{i + 1} / {len(self.records)}</div>"
        self.rec_film.show([(Path(o['image']).name, True) for o, _ in self.records], i)

    def show_comparison(self):
        name = self.cmp_pick.value
        for k, w in self.cmp_view.items():
            item = self.bench[k]['images'][name]
            w.value = panel(BACKENDS[k], self.tx_picture(name, item['image_size'], item['detections'], '#22D3B6'),
                            f"<b>{len(item['detections'])}</b> objects detected", C_BACK[k])

    # ---- actions
    def run(self, call, note):
        """Run an API call in the background; the progress line shows the note at once."""
        if self.pending:
            return
        self.pending = note
        self.message.value = ''
        self.sync(self.state or {'status': 'idle'})

        def work():
            try:
                call()
            except Exception as exc:
                self.message.value = f"<div class='tb' style='color:{C_FAIL}'><b>{esc(exc)}</b></div>"
            finally:
                self.pending = None
                self.wake.set()
        threading.Thread(target=work, daemon=True).start()

    def initialize(self, _):
        self.run(lambda: self.api('/api/init', {}, 420), 'Initializing hardware · RF off')

    def start(self, _):
        self.follow.value = True
        body = {'backend': self.backend.value, 'image': self.first.value, 'count': self.count.value}

        def call():
            if not self.api('/api/status').get('hardware_ready'):
                ready = self.api('/api/init', {}, 420)
                if not ready.get('hardware_ready'):
                    raise RuntimeError(ready.get('message', 'Hardware initialization failed'))
                self.pending = 'Starting'
            self.api('/api/start', body)
        self.run(call, 'Starting' if self.state.get('hardware_ready') else 'Initializing hardware first · RF off')

    def stop(self, _):
        self.stopping = self.state.get('job')
        self.run(lambda: self.api('/api/stop', {}), 'Stopping · RF is confirmed off at the end')

    def pick(self, i):
        with self.lock:
            if 0 <= i < len(self.state.get('frames', [])):
                self.follow.value = False
                self.show_frame(i)

    def follow_changed(self, change):
        self.follow.description = 'Following latest' if change['new'] else 'Follow latest'
        if change['new']:
            with self.lock:
                frames = self.state.get('frames', [])
                if frames:
                    self.show_frame(len(frames) - 1)

    # ---- live updates
    def loop(self):
        last = last_raw = None
        while not self.closed.is_set():
            try:
                with urllib.request.urlopen(API + '/api/status', timeout=6) as response:
                    raw = response.read()
                state = last if raw == last_raw and last else json.loads(raw)     # a finished batch is ~450 KB
                last_raw = raw
                if not self.online:
                    self.online, last = True, None
                with self.lock:
                    if state is not last:
                        self.state, last = state, state
                        self.render(state)
                    self.sync(state)
                    self.advance(state)
            except (OSError, ValueError, RuntimeError):
                self.online = False
                self.sync({'status': 'offline', 'message': 'Live service unavailable · recorded results still work'})
            except Exception as exc:
                self.message.value = f"<div class='tb' style='color:{C_FAIL}'>Display error: {esc(repr(exc))}</div>"
            if self.rec_play.value and time.monotonic() - self.rec_at > 1.8:
                self.rec_at = time.monotonic()
                self.rec_step(1)
            self.wake.clear()
            self.wake.wait(.35 if self.pending or self.state.get('status') in BUSY or self.follow_pending() else .8)

    def follow_pending(self):
        return self.follow.value and (-1 if self.shown is None else self.shown) + 1 < len(self.state.get('frames', []))

    def sync(self, s):
        status, ready = s['status'], bool(s.get('hardware_ready'))
        busy = status in BUSY or self.pending is not None
        hardware = (('Service Offline', '#6B7280') if status == 'offline' else ('Initializing Hardware', '#B45309') if status == 'initializing' else
                    ('Transmission Job Active', '#1D4ED8') if status in BUSY else ('Hardware Ready', C_RX) if ready else ('Hardware Not Initialized', '#6B7280'))
        dac_off = (s.get('result') or {}).get('dac_off')
        rf = (('RF On · transmitting', C_FAIL) if status == 'rf' else ('RF state unknown', '#6B7280') if status == 'offline' else
              ('RF Off', '#4B5563') if dac_off or status in ('idle', 'initializing', 'checking', 'inference', 'preflight') else
              ('RF shutting down', '#B45309') if status == 'processing' else ('RF off not confirmed', C_FAIL))
        value = "<div class='tb'>" + chip(*hardware) + chip(*rf) + (chip('LIVE OTA', C_RX) if status in BUSY[1:] else '')
        value += (f"<span class='tb-chip'>{esc(s['transport'])}</span>" if s.get('transport') else '') + '</div>'
        if value != self.header.value:
            self.header.value = value
        self.init_b.layout.display = 'none' if ready or status in BUSY else None
        self.init_b.disabled = busy or status == 'offline'
        self.stop_h.layout.display = None if status == 'rf' and self.tabs.selected_index != 1 else 'none'
        self.stop_b.disabled, self.stop_b.button_style = status != 'rf' or self.stopping == s.get('job'), 'danger' if status == 'rf' else ''
        self.start_b.disabled = busy or status == 'offline'
        for w in (self.backend, self.first, self.count):
            w.disabled = busy
        frames = s.get('frames', [])
        self.live_prev.disabled, self.live_next.disabled = not self.shown, (self.shown if self.shown is not None else -1) + 1 >= len(frames)
        self.to_analysis.layout.display = None if (s.get('result') or {}).get('metrics') else 'none'
        self.show_bar(s)

    def show_bar(self, s):
        status, total = s['status'], s.get('count') or self.count.value
        frames = [] if self.pending and status != 'rf' else s.get('frames', [])
        done, ok = len(frames), sum(f['success'] for f in frames)
        # Initialization reports its own steps, such as loading the FPGA after a reboot.
        phase = (f"{esc(s['message'])} · RF off" if status == 'initializing' else self.pending) or {'checking': 'Checking FPGA and RF', 'inference': 'Running YOLO26', 'preflight': 'Preparing OFDM records',
                                 'processing': 'Verifying CRC, EVM and BER', 'offline': s['message'], 'idle': 'Ready · press Start Live' if s.get('hardware_ready') else 'Ready · Start Live initializes the hardware first',
                                 'initializing': 'Initializing hardware · RF off'}.get(status)
        if phase is None:
            dac_off = (s.get('result') or {}).get('dac_off')
            phase = f"{'Completed' if status == 'complete' else 'Stopped'} · RF off confirmed" if status in ('complete', 'stopped') and dac_off else \
                    'Stopping · RF is confirmed off at the end' if status == 'rf' and self.stopping == s.get('job') else \
                    'Receiving images' if status == 'rf' and done else 'Checking reference signal' if s['message'].startswith('Reference check') else \
                    'Starting RF' if s['message'].startswith('RF acquisition') else s['message'].split(' · ')[0]
        if status == 'error':
            reason = 'Reference signal not good enough' if 'FFT window' in s['message'] or 'PHY gate' in s['message'] else s['message']
            phase = f"<span style='color:{C_FAIL}'>{esc(reason)} · press Start Live to try again</span>"
        right = '' if status == 'offline' or self.pending else f'Images received <b>{ok}</b> of {total}'
        elapsed = (s.get('result') or {}).get('elapsed_s') or (time.monotonic() - self.job_seen if status in BUSY[1:] and s.get('job') == self.job else None)
        if right and elapsed and 0 <= elapsed < 600:
            right += f' · {elapsed:.1f} s' if s.get('result') else f' · {elapsed:.0f} s'
        value = (f"<div class='tb' style='margin:8px 0 2px'><div class='tb-line'><b>{phase}</b><span>{right}</span></div>"
                 f"<div class='tb-bar'><div style='width:{100 * ok / total:.1f}%;background:{C_MAIN}'></div>"
                 f"<div style='width:{100 * (done - ok) / total:.1f}%;background:{C_FAIL}'></div></div></div>")
        if value != self.bar.value:
            self.bar.value = value

    def names(self, s):
        """Image order of the job, known before the frames arrive."""
        start, count = s.get('image'), s.get('count', 0)
        if start not in IMAGES:
            return []
        k = IMAGES.index(start)
        return [IMAGES[(k + i) % len(IMAGES)] for i in range(count)]

    def render(self, s):
        if s.get('job') != self.job:
            fresh = self.job is not None or s['status'] in BUSY
            self.job, self.shown, self.result_job, self.job_seen = s.get('job'), None, None, time.monotonic()   # board and host clocks differ
            if s.get('image') in IMAGES:
                self.first.value = s['image']
            if s.get('backend') in BACKENDS:
                self.backend.value = s['backend']
            if s.get('count') in (1, 6, 30):
                self.count.value = s['count']
            self.rx.value = panel('RX · Decoded from OFDM', empty('Waiting for the OFDM link'), 'Boxes are redrawn from the received bytes', C_RX)
            self.iq.value = panel('Received constellation', empty('No signal yet'), 'Measured 16-QAM symbols', C_IQ)
            self.raw.value = ''
            if not fresh and s.get('frames'):               # page opened after a finished job: go straight to its last image
                self.show_frame(len(s['frames']) - 1)
        if self.shown is None and s.get('observation') and not s.get('frames'):
            self.show_tx(s['observation'], s.get('backend'))
        if s['status'] in ('error', 'stopped') and self.shown is None and not s.get('frames'):
            self.rx.value = panel('RX · Decoded from OFDM', empty('No image received in this session'), 'Boxes are redrawn from the received bytes', C_RX)
        self.live_kpi.value = self.live_kpis(s)
        self.refresh_film(s)
        result = s.get('result')
        if result and result.get('metrics') and self.job != self.result_job:
            self.result_job = self.job
            self.show_analysis(s, result)

    def refresh_film(self, s):
        frames = s.get('frames', [])
        names = self.names(s)
        items = [(Path(frames[i]['observation']['image']).name, bool(frames[i]['success'])) if i < len(frames) else (n, None) for i, n in enumerate(names)]
        self.film.show(items, self.shown if self.shown is not None else -1)
        self.position.value = (f"<div class='tb tb-note'>Image {self.shown + 1} of {len(names)}</div>" if self.shown is not None else '')

    def advance(self, s):
        frames = s.get('frames', [])
        following = (self.shown if self.shown is not None else -1) + 1
        if self.follow.value and following < len(frames) and time.monotonic() - self.shown_at >= FRAME_S:
            self.show_frame(following)

    def show_tx(self, obs, backend):
        name = Path(obs['image']).name
        self.tx.value = panel('TX · YOLO26 detection', self.tx_picture(name, self.size(obs), obs['detections']),
                              f"{esc(name)} · <b>{len(obs['detections'])}</b> objects · {BACKENDS.get(backend, '')}", C_TX)

    def show_frame(self, i):
        f = self.state['frames'][i]
        self.shown, self.shown_at = i, time.monotonic()
        self.show_tx(f['observation'], self.state.get('backend'))
        objects = f.get('received_objects') or ([f['received']] if f.get('received') else [])
        valid, expected = [o for o in objects if o['valid']], f.get('expected', 1)
        crc = f"<b style='color:{C_RX if f['success'] else C_FAIL}'>{len(objects)}/{expected} CRC pass</b>"
        self.rx.value = panel('RX · Decoded from OFDM', self.rx_picture(self.size(f['observation']), valid), f'<b>{len(valid)}</b> objects recovered · {crc}', C_RX)
        points = f.get('iq') or []
        self.iq.value = panel('Received constellation', constellation(points) if points else empty('Not stored for this session'),
                              f'{len(points)} measured symbols · red marks: ideal 16-QAM', C_IQ)
        payloads = f.get('payloads') or [f.get('payload') or '—']
        self.raw.value = f"<div class='tb'><div class='tb-note'>Received records of this image, 16 bytes each</div><div class='tb-raw'>{'<br>'.join(map(esc, payloads))}</div></div>"
        self.refresh_film(self.state)

    def live_kpis(self, s):
        r = s.get('result') or {}
        m, frames = r.get('metrics'), s.get('frames', [])
        records = sum(len(f.get('received_objects') or ([f['received']] if f.get('received') else [])) for f in frames)
        first = r.get('first_crc_s') or s.get('first_crc_s')
        self.detail.value = "<div class='tb tb-note'>" + (' · '.join(map(esc, [
            f"Session {s['job']}", f"RF starts {r.get('rf_initializations', s.get('rf_initializations', '—'))}", f"reference retries {r.get('reference_retries', '—')}",
            f"reference EVM {r['reference']['rms_evm_percent']:.2f} %" if r.get('reference') else 'reference EVM —'])) if s.get('job') else 'No session yet') + '</div>'
        return kpis(
            kpi('Records Received', f"{r['records']}/{r['transmitted']}" if m else records or '—', '', 'one record per detected object', C_RX if m and r['records'] == r['transmitted'] else '#1F2937'),
            kpi('Payload EVM', f"{m['rms_evm_percent']:.2f}" if m else '—', '%' if m else '', 'RMS over the batch'),
            kpi('Payload BER', '0' if m and not m['bit_errors'] else f"{m['ber']:.1e}" if m else '—', '', f"{m['bit_errors']} of {m['bits']:,} bits" if m else 'measured before CRC'),
            kpi('Detection Latency', f"{r['timing']['total_ms']:.1f}" if m else '—', 'ms' if m else '', 'per image, last image'),
            kpi('First Image', f'{first:.1f}' if first else '—', 's' if first else '', 'Start Live to first CRC pass'))

    def show_analysis(self, s, r):
        m, frames = r['metrics'], s.get('frames', [])
        self.an_head.value = (f"<div class='tb'>{chip('LIVE OTA SESSION', C_RX)}<span class='tb-note'>{esc(s['job'])} · {BACKENDS.get(s.get('backend'), '')} · "
                              "updates after each batch</span></div>")
        self.an_kpi.value = self.live_kpis(s)
        self.an_iq.value = f"<img style='width:100%;margin:0' src='{r['constellation']}'>"
        evm = [100 * (d['error_power'] / d['reference_power']) ** .5 if d['reference_power'] else 0 for d in m['records']]
        bad = [d['bit_errors'] > 0 for d in m['records']]

        def errors(ax):
            ax.bar(range(1, len(evm) + 1), evm, color=[C_FAIL if b else C_MAIN for b in bad], width=.8)
            ax.axhline(12.5, color='#6B7280', ls='--', lw=1, label='12.5 % limit used for the reference signal')
            ax.legend(frameon=False, loc='upper left')
            ax.set(xlabel='Record (red: contains bit errors)', ylabel='EVM (%)', ylim=(0, max(17.5, max(evm) * 1.3)))
            ax.grid(axis='y')
            ax.set_axisbelow(True)
        self.an_errors.value = figure(errors)
        sent = [len(f['observation']['detections']) for f in frames]
        got = [sum(o['valid'] for o in (f.get('received_objects') or ([f['received']] if f.get('received') else []))) for f in frames]

        def objects(ax):
            x = range(1, len(sent) + 1)
            ax.bar([v - .2 for v in x], sent, .4, color='#9CA3AF', label='TX detected')
            ax.bar([v + .2 for v in x], got, .4, color=C_RX, label='RX recovered')
            ax.set(xlabel='Image', ylabel='Objects', ylim=(0, max(sent + [1]) * 1.25))
            ax.xaxis.get_major_locator().set_params(integer=True)
            ax.legend(frameon=False, ncol=2, loc='upper left')
        self.an_objects.value = figure(objects)
        t = r['timing']
        lines = [('Start Live to first image', r.get('first_crc_s'), 's'), ('Start Live to verified batch', r['elapsed_s'], 's'), ('Preprocess, per image', t['preprocess_ms'], 'ms'),
                 ('Inference, per image', t['inference_call_ms'], 'ms'), ('Postprocess, per image', t['postprocess_ms'], 'ms')]
        self.an_link.value = "<div class='tb'><table class='tb-table'>" + ''.join(
            f"<tr><td>{n}</td><td style='text-align:right'><b>{v:.1f} {u}</b></td></tr>" for n, v, u in lines if v is not None) + (
            f"<tr><td>Transport</td><td style='text-align:right'><b>{esc(r.get('transport') or '—')}</b></td></tr></table>"
            "<div class='tb-note' style='margin-top:6px'>Per-image times are from the last image of the batch.</div></div>")

    def close(self):
        self.closed.set()
        self.wake.set()
        W.Widget.close_all()                        # old widgets would be re-sent whenever the page is reopened
