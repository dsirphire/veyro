'use strict';
let scanTimer, scanIndexData=null, scanKeys=[];
function beep(good){if(!soundEnabled)return;try{const a=new AudioContext();const o=a.createOscillator(),g=a.createGain();o.frequency.value=good?880:240;g.gain.value=.08;o.connect(g);g.connect(a.destination);o.start();o.stop(a.currentTime+.18);o.onended=()=>a.close()}catch(e){}}
function scanMatch(q){
  q=up(q);if(!q)return 'empty';
  if(scanIndexData!==data){scanIndexData=data;scanKeys=[...new Set([...byOrder.keys(),...byAwb.keys()])].sort();}
  const exact=byOrder.has(q)||byAwb.has(q)||isProcessed(q);
  if(isProcessed(q)&&Object.keys(ops.processed||{}).some(k=>k!==q&&k.startsWith(q)))return 'prefix';
  let lo=0,hi=scanKeys.length;while(lo<hi){const mid=(lo+hi)>>>1;if(scanKeys[mid]<=q)lo=mid+1;else hi=mid;}
  if(exact&&scanKeys[lo]?.startsWith(q))return 'prefix';
  return exact?'exact':'unknown';
}
function hint(s){$('scanHint').textContent=s;}
function scheduleScan(){clearTimeout(scanTimer);if(!data||$('scanner').hidden||!$('autoScan').checked)return;const q=$('query').value.trim();if(!q){hint('Ready to scan · Enter or Check shipment also works');return;}hint('Reading identifier…');scanTimer=setTimeout(()=>{if(!data||$('scanner').hidden||!$('autoScan').checked||$('query').value.trim()!==q)return;if(busy){scheduleScan();return;}const m=scanMatch(q);if(m==='exact')submitScan();else hint(m==='prefix'?'Exact ID is also a prefix of a longer ID. Press Enter or Check shipment to confirm.':'No exact match yet · finish typing or press Enter to check manually.');},450);}
$('query').addEventListener('input',scheduleScan);
$('autoScan').addEventListener('change',()=>{clearTimeout(scanTimer);if($('autoScan').checked)scheduleScan();else hint('Manual mode · press Enter or Check shipment');});
$('form').onsubmit=e=>{e.preventDefault();submitScan();};
function submitScan(){
  clearTimeout(scanTimer);if(!data)return;const q=$('query').value.trim();if(!q)return;
  if(busy){hint('Previous scan saving · next input retained');if($('autoScan').checked)scheduleScan();return;}
  $('query').value='';$('query').focus({preventScroll:true});hint('Checking and saving scan…');
  run(async()=>{try{
    const text=lookup(q),lines=text.split('\n'),action=lines[0],id=up(lines.find(x=>x.startsWith('Order: '))?.slice(7)||''),awb=lines.find(x=>x.startsWith('AWB: '))?.slice(5)||'',n=clone();let display=text;
    const pendingAction=action.startsWith('GENERATE LABEL')?'GENERATE LABEL':action.startsWith('CHANGE LABEL')?'CHANGE LABEL':'';
    if(id&&safeId(id)&&pendingAction){if(own(n.resolved,id)&&n.resolved[id].state==='LABEL UPDATED — unverified'&&n.resolved[id].previous?.awb===awb){display='LABEL ALREADY UPDATED — verify new AWB before dispatch\n'+text;}else{delete n.resolved[id];n.pending[id]={id,awb,action:pendingAction,time:now()};}}
    if(id&&action.startsWith('RTO DELIVERED')){const k=JSON.stringify([id,up(awb)]);if(!own(n.refunds,k))n.refunds[k]={id,awb,date:lines.find(x=>x.startsWith('RTO delivered: '))?.slice(15)||'Unknown',time:now(),state:'REVIEW REFUND'};if(n.refunds[k].state==='REFUND RECORDED')display='REFUND ALREADY RECORDED — verify before any payment\n'+text;}const imported=processedScanId(q);if(imported){display+='\nAlready processed: '+imported+' — previously saved work record';}n.history.push({time:now(),query:q,id:id||imported||'',action:(imported?'ALREADY PROCESSED · ':'')+display.split('\n')[0]});await commit(reconcile(n));renderResult(display,q);if(imported){const warning=node('div','ALREADY PROCESSED — '+imported,'processed-alert');$('result').prepend(warning);}beep(!imported&&action.startsWith('VALIDITY'));hint('Scan saved locally · ready for next order');
  }catch(e){if(!$('query').value)$('query').value=q;hint('Scan not confirmed saved · press Enter to retry');throw e;}finally{if(!$('scanner').hidden&&data)$('query').focus({preventScroll:true});}});
}
function node(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;}
function renderResult(text,q){
 const root=$('result');root.replaceChildren();const lines=text.split('\n'),heading=lines.shift();const good=heading.startsWith('VALIDITY'),bad=heading.startsWith('BLOCK')||heading.startsWith('HOLD');root.className='result scan-result '+(bad?'bad':good?'good':'');
 const header=node('div',undefined,'result-header');const marker=node('span',bad?'!':good?'✓':'!','result-marker');const title=node('div');title.append(node('small',bad?'DO NOT DISPATCH':good?'VERIFY BEFORE DISPATCH':'ACTION REQUIRED','result-kicker'),node('h3',heading));header.append(marker,title);root.append(header);
 const details=node('div',undefined,'scan-details'),items=node('div',undefined,'scan-products');let productMode=false,total='',notes=[];
 for(const line of lines){if(line==='Products:'){productMode=true;continue;}if(line.startsWith('Total quantity:')||line==='Quantity requires manual review'){total=line;productMode=false;continue;}if(line==='Verify courier status before dispatch.'||line.includes('— preview')){notes.push(line);continue;}if(productMode){const m=line.match(/^(.*) × (.*)$/);const row=node('div',undefined,'scan-item');row.append(node('span',m?m[1]:line),node('strong',m?'× '+m[2]:'','qty'));items.append(row);continue;}const sep=line.indexOf(': ');if(sep>0){const cell=node('div',undefined,'scan-field');cell.append(node('small',line.slice(0,sep)),node('strong',line.slice(sep+2)));details.append(cell);}else notes.push(line);}
 if(details.childNodes.length)root.append(details);if(items.childNodes.length){const bar=node('div',undefined,'products-head');bar.append(node('h4','Expected products'),node('strong',total||'','qty-total'));root.append(bar,items);}else if(total)root.append(node('p',total));
 for(const note of notes)root.append(node('div',note,'scan-note'));root.append(node('small','Scan saved locally · '+q,'scan-saved'));root.hidden=false;
}
