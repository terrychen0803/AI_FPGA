#!/usr/bin/env python3
"""Regenerate report figures from the bundled experiment data."""
from pathlib import Path
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HERE=Path(__file__).resolve().parent
summary=json.loads((HERE/'data/inference_rf_summary.json').read_text())
live=json.loads((HERE.parents[1]/'docs/live_benchmark/summary.json').read_text())
iq=np.load(HERE/'data/ofdm_eval_symbols.npz')
keys=['arm','dpu','gpu']
labels=['ARM CPU','FPGA DPU','Host GPU']
colors=['#4c5866','#4477aa','#228833']
plt.rcParams.update({'font.family':'serif','font.serif':['Liberation Serif','DejaVu Serif'],'font.size':10,'axes.labelsize':10,'axes.titlesize':11,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42,'svg.fonttype':'none','figure.dpi':150,'savefig.dpi':300,'axes.linewidth':0.8})
x=np.arange(3)
def save(fig,name):
    fig.tight_layout(pad=1.0)
    for ext in ('png','svg','pdf'):fig.savefig(HERE/f'{name}.{ext}',bbox_inches='tight',facecolor='white')
    plt.close(fig)
def bars(ax,values,ylabel,fmt='.2f'):
    rect=ax.bar(x,values,color=colors,width=.58,edgecolor='#252525',linewidth=.7)
    ax.set_xticks(x,labels);ax.set_ylabel(ylabel);ax.grid(axis='y',linestyle=':',alpha=.4);ax.set_axisbelow(True)
    ax.bar_label(rect,labels=[format(v,fmt) for v in values],padding=3,fontsize=9);ax.set_ylim(0,max(values)*1.20)
def paired(ax,a,b,ylabel,leg=('P50','P95')):
    width=.34
    for offset,data,face,hatch,label in [(-width/2,a,'#4477aa','',leg[0]),(width/2,b,'white','///',leg[1])]:
        rect=ax.bar(x+offset,data,width,label=label,edgecolor='#334155',color=face,hatch=hatch,linewidth=.8)
        ax.bar_label(rect,labels=[f'{v:.1f}' for v in data],padding=3,fontsize=8)
    ax.set_xticks(x,labels);ax.set_ylabel(ylabel);ax.grid(axis='y',linestyle=':',alpha=.4);ax.set_axisbelow(True);ax.set_ylim(0,max(a+b)*1.35);ax.legend(frameon=False,loc='upper right',ncol=2,fontsize=9)
fig,ax=plt.subplots(1,2,figsize=(8.2,3.2))
paired(ax[0],[summary[k]['metrics']['total_ms']['p50'] for k in keys],[summary[k]['metrics']['total_ms']['p95'] for k in keys],'Inference pipeline latency (ms)')
ax[0].set_title('(a) Preprocess + inference + postprocess')
bars(ax[1],[summary[k]['fps'] for k in keys],'Measured throughput (frames/s)')
ax[1].set_title('(b) Loop-wall throughput')
save(fig,'06_inference_performance')
fig,ax=plt.subplots(1,2,figsize=(8.2,3.2),sharey=True)
for a,field,title in zip(ax,['cold_ms','continuous_ms'],['(a) Start to first CRC PASS (n=3)','(b) Start to subsequent CRC PASS (n=15)']):
    paired(a,[live[k][field]['p50']/1000 for k in keys],[live[k][field]['p95']/1000 for k in keys],'End-to-end latency (s)')
    a.set_title(title)
save(fig,'07_end_to_end_latency')
fig,ax=plt.subplots(1,2,figsize=(8.2,3.2))
bars(ax[0],[live[k]['sampled_board_rail_w']['mean'] for k in keys],'Mean monitored RFSoC rails (W)');ax[0].set_title('(a) RFSoC rail telemetry')
bars(ax[1],[live[k]['sampled_host_gpu_w']['mean'] for k in keys],'Mean host GPU board power (W)');ax[1].set_title('(b) GPU telemetry (includes idle)')
save(fig,'08_component_power')
fig,ax=plt.subplots(1,2,figsize=(8.2,3.2))
bars(ax[0],[live[k]['sampled_interval_board_rail_j_per_record']['mean'] for k in keys],'RFSoC rail energy (J / CRC PASS)');ax[0].set_title('(a) Monitored RFSoC rails')
bars(ax[1],[live[k]['sampled_interval_host_gpu_j_per_record']['mean'] for k in keys],'GPU energy (J / CRC PASS)');ax[1].set_title('(b) GPU board (includes idle)')
save(fig,'09_component_energy')
fig,axes=plt.subplots(1,3,figsize=(9.6,3.45),sharex=True,sharey=True)
levels=iq['levels']
for i,(ax,k,label) in enumerate(zip(axes,keys,labels)):
    rx,ref=iq[k+'_rx'],iq[k+'_ref']
    norm=np.sqrt(np.mean(abs(ref)**2));evm=100*np.sqrt(np.mean(abs(rx-ref)**2))/norm
    # Plot every locked application data symbol, without refitting from payload.
    ax.scatter(rx.real/norm,rx.imag/norm,s=2,alpha=.13,color=colors[i],rasterized=True)
    ideal=np.array([a+1j*b for a in levels for b in levels])/norm
    ax.scatter(ideal.real,ideal.imag,c='#b22222',marker='+',s=55,linewidths=1.3,label='Ideal 16-QAM')
    bit_errors=sum(run['bit_errors'] for run in summary[k]['rf_runs'])
    ax.set_title(f'({chr(97+i)}) {label}\nEVM {evm:.2f}% | BER {bit_errors}/{len(rx)*4:,}')
    ax.set_xlabel('Normalized I');ax.set_aspect('equal');ax.grid(linestyle=':',alpha=.35)
    ax.set_xlim(-1.6,1.6);ax.set_ylim(-1.6,1.6);ax.set_xticks([-1,0,1]);ax.set_yticks([-1,0,1])
axes[0].set_ylabel('Normalized Q');axes[-1].legend(frameon=False,fontsize=8,loc='lower center')
save(fig,'10_ofdm_constellation')
fig,ax=plt.subplots(figsize=(6.4,3.5))
for k,c,label in zip(keys,colors,labels):
    rx,ref=iq[k+'_rx'],iq[k+'_ref'];err=100*abs(rx-ref)/np.sqrt(np.mean(abs(ref)**2))
    ax.hist(err,bins=np.arange(0,40.5,.5),histtype='step',density=True,color=c,linewidth=1.5,label=label)
ax.set(xlabel='Normalized error magnitude (%)',ylabel='Probability density',xlim=(0,30));ax.legend(frameon=False);ax.grid(linestyle=':',alpha=.35)
save(fig,'11_ofdm_error_distribution')
