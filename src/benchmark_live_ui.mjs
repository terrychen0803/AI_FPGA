import {spawn} from 'node:child_process';
const chrome=spawn('google-chrome',['--headless','--no-sandbox','--disable-gpu','--remote-debugging-port=0','--user-data-dir=/tmp/rfsoc-benchmark-cdp-profile','--window-size=1440,900','http://127.0.0.1:8765/'],{stdio:['ignore','ignore','pipe']});
try{
 const ws=await new Promise((resolve,reject)=>{const t=setTimeout(()=>reject(Error('Chrome timeout')),6000);chrome.stderr.on('data',b=>{const m=b.toString().match(/DevTools listening on (ws:\/\/[^\s]+)/);if(m){clearTimeout(t);resolve(m[1])}})});
 const tabs=await(await fetch('http://127.0.0.1:'+new URL(ws).port+'/json')).json();const sock=new WebSocket(tabs.find(x=>x.type==='page').webSocketDebuggerUrl);await new Promise((res,rej)=>{sock.onopen=res;sock.onerror=rej});let id=0;const calls=new Map();sock.onmessage=e=>{const r=JSON.parse(e.data);if(calls.has(r.id)){calls.get(r.id)(r);calls.delete(r.id)}};
 const call=async(method,params)=>{const i=++id;return await new Promise(res=>{calls.set(i,res);sock.send(JSON.stringify({id:i,method,params}))})};
 const run=async expression=>{const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.result.exceptionDetails)throw Error(JSON.stringify(r.result.exceptionDetails));return r.result.result.value};
 const wait=async(fn,seconds)=>{for(let i=0;i<seconds*2;i++){if(await fn())return;await new Promise(r=>setTimeout(r,500))}throw Error('Timeout')};
 await wait(()=>run("typeof lastLive !== 'undefined' && !!document.querySelector('#liveStart')"),10);
 console.log('UI loaded');
 await wait(()=>run("!busy(lastLive)"),240);
 if(!await run("lastLive.hardware_ready")){
  const initStarted=Date.now();
  await run("document.querySelector('#liveInit').click();true");
  await wait(()=>run("lastLive.hardware_ready"),55);
  console.log('Hardware initialization (ms)',Date.now()-initStarted);
 }

 const fs=await import('node:fs');
 const output=process.argv[2];
 const results=[];
 for(let round=0;round<3;round++) for(const backend of ['arm','dpu','gpu']){
 await wait(()=>run("!busy(lastLive)"),240);
 const previous=await run("lastLive.job");
 await run(`document.querySelector('#liveBackend').value='${backend}';document.querySelector('#liveImage').value='bus.jpg';document.querySelector('#liveCount').value='6';document.querySelector('#liveImage').dispatchEvent(new Event('change'));window.benchStart=performance.now();document.querySelector('#liveStart').click();true`);
 await wait(()=>run(`lastLive.job!==${JSON.stringify(previous??null)} && lastLive.backend==='${backend}'`),15);
 const frames=[];
 for(let i=0;i<6;i++){
 try{await wait(()=>run(`(lastLive.frames||[]).length>${i} || !busy(lastLive)`),240);
 const frame=await run(`(async()=>{const f=(lastLive.frames||[])[${i}];if(!f)return null;document.querySelector('#liveRecords').children[${i}].click();await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));return {image:f.observation.image.split('/').pop(),crc:document.querySelector('#liveCRC').textContent,success:f.success,ms:performance.now()-benchStart}})()`);
 if(!frame)break;frames.push(frame);}catch(e){console.log(String(e));break}
 }
 await wait(()=>run("!busy(lastLive)"),240);
 const status=await run("({job:lastLive.job,status:lastLive.status,delivered:lastLive.completed_records,metrics:lastLive.result?.metrics,initializations:lastLive.result?.rf_initializations,elapsed:lastLive.result?.elapsed_s,ref:lastLive.result?.reference,retries:lastLive.result?.reference_retries})");
 const row={round,backend,frames,...status};results.push(row);fs.writeFileSync(output,JSON.stringify(results,null,2));console.log(JSON.stringify({round,backend,status:status.status,frames,initializations:status.initializations}));
 }
 sock.close();
 }finally{chrome.kill()}
