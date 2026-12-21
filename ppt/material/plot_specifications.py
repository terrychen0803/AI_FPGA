"""Render the PHY and checkpoint specifications for the final report."""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
trace = json.loads((HERE/'data/yolo26_actual_layers.json').read_text())
raw = trace['unfused_checkpoint']['logical_layers']
fused = trace['fused_inference']['logical_layers']
tensor = json.loads((REPO/'models/dpu_tensor_spec.json').read_text())
phy = json.loads((REPO/'deployment/coexist_vitis2024_2_csa_lpd_irqfix/features.json').read_text())
plt.rcParams.update({'font.family':'DejaVu Serif','font.size':10,'pdf.fonttype':42,'svg.fonttype':'none'})
ink, blue, pale = '#202d39', '#365d80', '#e9f0f6'

def save(fig,name):
    for ext in ('pdf','svg','png'):
        fig.savefig(HERE/f'{name}.{ext}',dpi=300,bbox_inches='tight',pad_inches=.16)
    svg = HERE / f"{name}.svg"
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text().splitlines()) + "\n")
    plt.close(fig)

def table(ax,rows,widths):
    ax.axis('off')
    t=ax.table(cellText=rows[1:],colLabels=rows[0],colWidths=widths,cellLoc='left',colLoc='left',bbox=[0,0,1,1])
    t.auto_set_font_size(False)
    t.set_fontsize(9.4)
    for (i,j),c in t.get_celld().items():
        c.visible_edges='BT' if i==0 else ('B' if i==len(rows)-1 else 'open')
        c.set_linewidth(.8)
        c.set_edgecolor(ink)
        if i==0:
            c.set_text_props(weight='bold',color=ink)

fs=phy['ofdm_sample_rate_hz']
assert phy['rate_change']*fs==phy['converter_complex_rate_hz']
fig=plt.figure(figsize=(9,6.2))
ax=fig.add_axes([.04,.36,.92,.58])
table(ax,[
 ['Parameter','Implemented value'],
 ['RF path','500 MHz · DAC B → antenna → ADC C (single RFSoC4x2)'],
 ['RFDC / complex stream','4.9152 GS/s · RFDC ×16 / ÷16 · 307.2 MS/s'],
 ['PL rate conversion / OFDM rate',f"CIC ×{phy['rate_change']} / ÷{phy['rate_change']} · {fs/1000:g} kS/s"],
 ['FFT / cyclic prefix',f'64 points / 60 samples · spacing {fs/64/1000:.3f} kHz'],
 ['Data bins / modulation','0–16, 48–63 · 33 bins · 16-QAM'],
 ['Pilot bins / reference levels','0–17, 47–63 · 35 bins · real ±8192 before scaling'],
 ['Nominal bin-count bandwidth','309.375 kHz (data) / 328.125 kHz (pilot)'],
 ['Frame / nominal bit rates','248 samples · 132 mapped bits or 128 record bits per frame'],
 ['Application record','16 bytes incl. CRC-16/CCITT-FALSE · no FEC · 1 padding nibble'],
], [.35,.65])
ax=fig.add_axes([.09,.17,.82,.13])
for left,w,label,fc in [(0,60,'CP\n60',pale),(60,64,'Pilot\n64','white'),(124,60,'CP\n60',pale),(184,64,'Data\n64','white')]:
    ax.add_patch(Rectangle((left,0),w,1,facecolor=fc,edgecolor=ink))
    ax.text(left+w/2,.5,label,ha='center',va='center')
ax.set(xlim=(0,248),ylim=(0,1),xticks=[0,60,124,184,248],yticks=[],xlabel='Complex sample offset (frame boundaries)')
ax.tick_params(length=3)
for spine in ax.spines.values():
    spine.set_visible(False)
fig.text(.5,.06,'413.333 µs per pilot–data pair · 319.355 kbit/s mapped · 309.677 kbit/s record bits (nominal)',ha='center',fontsize=9)
fig.suptitle('Table I. Implemented narrowband OFDM PHY',y=.985,weight='bold')
save(fig,'12_phy_specification')

fig,ax=plt.subplots(figsize=(9,4.1))
ax.axis('off')
def box(x,y,w,h,label):
    ax.add_patch(Rectangle((x,y),w,h,facecolor=pale,edgecolor=blue,transform=ax.transAxes))
    ax.text(x+w/2,y+h/2,label,ha='center',va='center',transform=ax.transAxes,fontsize=9)
def arrow(x,y,x2,y2):
    ax.annotate('',xy=(x2,y2),xytext=(x,y),xycoords='axes fraction',
                arrowprops={'arrowstyle':'-|>','color':ink,'shrinkA':0,'shrinkB':0})
box(.01,.45,.16,.20,'RGB input\n3 × 640 × 640')
box(.215,.45,.20,.20,'Backbone · L0–L10\nConv, C3k2, SPPF\nL4 / L6 / L10')
box(.46,.45,.23,.20,'Neck · L11–L22\nTop-down + bottom-up\nL16 / L19 / L22')
box(.735,.45,.245,.20,'Detect · L23\nP3 / P4 / P5\nSingle class: person')
arrow(.17,.55,.215,.55);arrow(.415,.55,.46,.55);arrow(.69,.55,.735,.55)
box(.735,.09,.245,.20,'FP32 ONNX\nARM / GPU · decoded 1 × 300 × 6')
box(.735,.80,.245,.18,'INT8 XModel · DPU\nSix NHWC raw tensors')
arrow(.8575,.45,.8575,.29);arrow(.8575,.65,.8575,.80)
ax.text(.29,.17,'Neck outputs into Detect (C × H × W)\nP3: 64 × 80 × 80   P4: 128 × 40 × 40\nP5: 256 × 20 × 20',ha='center',va='center',transform=ax.transAxes)
ax.set_title('Fig. 13. Actual YOLO26-fullcnn deployment graph',weight='bold',pad=15)
save(fig,'13_yolo26_architecture')

def dimensions(row):
    s=row['output_shape']
    return '1 × 300 × 6 (decoded)' if row['id']==23 else ' × '.join(map(str,s[1:]))
def from_label(row):
    f=row['from']
    return ', '.join(map(str,f)) if isinstance(f,list) else str(f)
header=['Layer','Stage','Operation','From','Output C × H × W','Checkpoint','Fused']
rows=[[r['id'],r['section'],r['module'],from_label(r),dimensions(r),f"{r['parameters']:,}",f"{q['parameters']:,}"] for r,q in zip(raw,fused)]
with (HERE/'data/yolo26_logical_layers.csv').open('w',newline='') as f:
    writer=csv.writer(f,lineterminator=chr(10));writer.writerow(header);writer.writerows(rows)
fig,ax=plt.subplots(figsize=(9,8.8))
table(ax,[header,*rows,['Total','','','','','2,516,350','2,388,151']],[.065,.12,.118,.12,.252,.17,.155])
fig.suptitle('Table II. Checkpoint layer outputs and parameter counts',weight='bold',y=.994)
fig.text(.5,.015,'Batch 1 omitted from feature map shapes. −1 means previous layer. Head row reports the decoded output (N × K × values).',ha='center',fontsize=8)
fig.subplots_adjust(top=.955,bottom=.047,left=.035,right=.98)
save(fig,'14_yolo26_layer_parameters')

fig,ax=plt.subplots(figsize=(8.5,2.7))
head=[['Scale / stride','BBox output (NHWC)','BBox scale','Class output (NHWC)','Class scale']]
for i,hw in enumerate((80,40,20)):
    box_spec,cls_spec=tensor['outputs'][i],tensor['outputs'][i+3]
    assert box_spec['shape']==[1,hw,hw,4] and cls_spec['shape']==[1,hw,hw,1]
    head.append([f'P{i+3} / {640//hw}', ' × '.join(map(str,box_spec['shape'])),str(box_spec['scale']),
                 ' × '.join(map(str,cls_spec['shape'])),str(cls_spec['scale'])])
table(ax,head,[.16,.25,.13,.29,.17])
fig.suptitle('Table III. DPU INT8 output tensors measured through VART',weight='bold')
fig.text(.5,.03,'Input: 1 × 640 × 640 × 3, contiguous NHWC INT8 (scale 1/64). ARM decodes the raw one-to-one head.',ha='center',fontsize=9)
fig.subplots_adjust(top=.79,bottom=.16,left=.04,right=.96)
save(fig,'15_yolo26_dpu_tensors')
