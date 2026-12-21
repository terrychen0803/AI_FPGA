"""Compare same-board monotonic intervals; never infer concurrency from process lifetime alone."""
import argparse,json,hashlib
from pathlib import Path

def readlines(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ready',type=Path,required=True)
    parser.add_argument('--workload',type=Path,required=True)
    parser.add_argument('--rf-activity',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    a=parser.parse_args()
    ready=json.loads(a.ready.read_text());calls=readlines(a.workload);events=readlines(a.rf_activity)
    if not ready.get('runner_retained') or not ready.get('boot_id'):raise ValueError('Runner readiness identity missing')
    if not calls or not events:raise ValueError('Both actual execution logs are required')
    if any(e.get('boot_id')!=ready['boot_id'] for e in events):raise ValueError('Monotonic timestamps are not from the same board boot')
    if any(c.get('boot_id')!=ready['boot_id'] or c.get('pid')!=ready['pid'] for c in calls):raise ValueError('Workload log does not identify the retained Runner process')
    starts=[e['monotonic_ns'] for e in events if e['event']=='rf_initialized']
    stops=[e['monotonic_ns'] for e in events if e['event']=='rf_stopped']
    if len(starts)!=1 or len(stops)!=1 or starts[0]>=stops[0]:raise ValueError('Exactly one completed RF activity interval required')
    if any(not ready['monotonic_ns']<=c['begin_monotonic_ns']<=c['execute_begin_monotonic_ns']<c['execute_end_monotonic_ns']<=c['end_monotonic_ns'] for c in calls):raise ValueError('Invalid DPU execute/wait intervals')
    if any(calls[i]['end_monotonic_ns']>calls[i+1]['begin_monotonic_ns'] for i in range(len(calls)-1)):raise ValueError('Sequential Runner log is not ordered')
    active=[c for c in calls if starts[0]<=c['execute_begin_monotonic_ns'] and c['execute_end_monotonic_ns']<=stops[0]]
    evidence=[]
    for e in events:
        if e['event'] not in ('reference_capture','application_capture'):continue
        begin,end=e['begin_monotonic_ns'],e['monotonic_ns']
        if not starts[0]<=begin<end<=stops[0]:raise ValueError('Capture outside initialized RF interval')
        intersect=[c['iteration'] for c in active if max(begin,c['execute_begin_monotonic_ns'])<min(end,c['execute_end_monotonic_ns'])]
        evidence.append({'event':e['event'],'generation':e.get('generation'),'frame':e['frame'],
          'begin_monotonic_ns':begin,'end_monotonic_ns':end,'intersecting_dpu_iterations':intersect})
    app=[e for e in evidence if e['event']=='application_capture']
    overlap=[e for e in app if e['intersecting_dpu_iterations']]
    report={'application_capture_overlap_observed':bool(overlap),
      'fully_enclosed_dpu_calls_in_initialized_rf_interval':len(active),
      'application_capture_count':len(app),'application_captures_with_dpu_overlap':len(overlap),
      'boot_id':ready['boot_id'],'model_sha256':ready['model_sha256'],
      'inputs_sha256':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (a.ready,a.workload,a.rf_activity)},
      'capture_evidence':evidence,
      'scope':'Successful VART execute_async/wait intervals overlap actual RF snapshot operations. Does not resolve individual accelerator clock cycles, RF quality, or validate payload delivery; inspect those separately.'}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open('x') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('capture_evidence','inputs_sha256')},indent=2))
    if not overlap:raise SystemExit('No application capture / DPU workload overlap established')

if __name__=='__main__':main()
