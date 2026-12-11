const $ = id => document.getElementById(id);
let state = null, selectedCircuit = 'reference', selectedGate = null, lastEventCount = 0, polling = false;
async function api(path, body) { const r = await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}); const data=await r.json(); if(!r.ok) throw new Error(data.error||'Request failed'); return data; }
async function uploadFile(kind,file){ if(!file)return; const content=await file.text(); const data=await api('/api/upload',{kind,filename:file.name,content}); state=data.state; $(kind==='reference'?'referenceName':'faultyName').textContent=file.name; render(); }
$('referenceFile').addEventListener('change',e=>uploadFile('reference',e.target.files[0]).catch(showError));
$('faultyFile').addEventListener('change',e=>uploadFile('faulty',e.target.files[0]).catch(showError));

$('testerFile').addEventListener('change', async e => {
    const file = e.target.files[0];
    if (!file) return;

    try {
        const content = await file.text();

        const data = await api('/api/tester-upload', {
            filename: file.name,
            content
        });

        state = data.state;
        $('testerFileName').textContent = file.name;
        render();
        showError('');
    } catch (error) {
        showError(error.message);
    }
});
$('testerAnalyzeBtn').onclick = async () => {
    try {
        await api('/api/tester-analyze', {});
        $('testerAnalyzeBtn').disabled = true;
        showError('');
        await refresh();
    } catch (error) {
        showError(error.message);
    }
};
$('runBtn').onclick=async()=>{try{await api('/api/analyze',{max_tests:Number($('budget').value)||0});$('runBtn').disabled=true;showError('');await refresh();}catch(e){showError(e.message)}};
$('repairBtn').onclick=async()=>{try{const d=await api('/api/repair',{});state=d.state;render();}catch(e){showError(e.message)}};
$('verifyBtn').onclick=async()=>{try{const d=await api('/api/verify',{});state=d.state;render();}catch(e){showError(e.message)}};
$('exportBtn').onclick=()=>{if(!state)return;const blob=new Blob([JSON.stringify(state,null,2)],{type:'application/json'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='logic-detective-diagnosis.json';a.click();URL.revokeObjectURL(a.href)};
document.querySelectorAll('.switch').forEach(b=>b.onclick=()=>{selectedCircuit=b.dataset.circuit;document.querySelectorAll('.switch').forEach(x=>x.classList.toggle('active',x===b));renderCircuit()});
function showError(msg){$('error').textContent=msg||''}
async function refresh(){try{const r=await fetch('/api/state',{cache:'no-store'});state=await r.json();render();const modeARunning = state.running;
const testerRunning = state.tester_log?.running;

$('runBtn').disabled = modeARunning || !state.reference || !state.faulty;

$('testerAnalyzeBtn').disabled =
    testerRunning || !state.reference || !state.tester_log?.observation_count;

if (modeARunning || testerRunning) {
    setTimeout(refresh, 650);
}}catch(e){showError(e.message)}}
function render(){if(!state)return;$('status').textContent=state.status;$('error').textContent=state.error||'';$('referenceName').textContent=state.reference?.filename||'Not loaded';$('faultyName').textContent=state.faulty?.filename||'Not loaded';$('runBtn').disabled=state.running||!state.reference||!state.faulty;const d=state.diagnosis;$('diagnosisStatus').textContent=d?d.status:'Awaiting analysis';$('diagnosisReason').textContent=d?d.reason:'The adaptive diagnosis result will appear here.';$('hypothesisCount').textContent=d?d.remaining.length:'—';$('actualRuns').textContent=d?d.actual_faulty_executions:'—';$('predictionRuns').textContent=d?d.prediction_simulations:'—';$('iterationCount').textContent=`${(state.events||[]).filter(e=>e.kind==='iteration').length} iterations`;$('rankings').innerHTML=d&&d.rankings.length?d.rankings.map(x=>`<div class="ranking-item"><span>#${x.rank} · ${esc(x.gate)} (${esc(x.gate_type)})</span><b>${x.score}</b></div>`).join(''):'<div class="empty">No ranked suspects yet.</div>';
renderEvents();renderTesterLog();$('repairBtn').disabled=!d||d.status!=='UNIQUE'||state.running;$('verifyBtn').disabled=!state.repair?.accepted||state.running;$('exportBtn').disabled=!d;$('repairResult').textContent=state.repair?`${state.repair.accepted?'ACCEPTED':'NOT ACCEPTED'} — ${state.repair.reason}${state.repair.changes.length?' | '+state.repair.changes.map(c=>`${c.gate}: ${c.before} → ${c.after}`).join('; '):''}`:'No repair attempted.';$('verificationResult').textContent=state.verification?`${state.verification.passed?'PASS':'FAIL'} — ${state.verification.reason} (${state.verification.passed_count}/${state.verification.checked} passed)`:'No independent verification yet.';renderCircuit();}
function renderEvents(){const events=state.events||[];if(!events.length){$('eventList').innerHTML='<div class="empty">AFTS events will appear here as the backend emits them.</div>';return;}$('eventList').innerHTML=events.map(e=>{if(e.kind==='initial_filter')return `<article class="event"><h3>Original Stage 2 evidence filter</h3><p>${esc(e.message)}</p><p class="bad">Eliminated: ${esc((e.eliminated||[]).join(', ')||'None')}</p><p class="good">Remaining: ${esc((e.remaining||[]).join(', ')||'None')}</p></article>`;return `<article class="event"><h3>Iteration ${e.iteration} · selected ${fmtVector(e.vector)}</h3><p>${esc(e.selection_reason)}</p><p>Predictions evaluated: ${e.candidate_vectors_evaluated} · largest partition: ${e.largest_partition} · separated pairs: ${e.separated_pairs}</p><pre>Predicted:
${Object.entries(e.predicted_signatures||{}).map(([k,v])=>`${k}: ${fmtVector(v)}`).join('\n')}
Observed faulty output: ${fmtVector(e.actual_signature)}</pre><p class="bad">Eliminated: ${esc((e.eliminated||[]).join(', ')||'None')}</p><p class="good">Remaining: ${esc((e.remaining||[]).join(', ')||'None')}</p></article>`}).join('');$('eventList').scrollTop=$('eventList').scrollHeight;}
function fmtVector(v){return v?'{'+Object.entries(v).map(([k,x])=>`${k}=${x}`).join(', ')+'}':'—'}
function renderCircuit(){const c=selectedCircuit==='repaired'?null:state?.[selectedCircuit];if(selectedCircuit==='repaired'&&state?.repair?.accepted){$('circuitCanvas').innerHTML='<div class="empty">The repaired circuit is represented by the accepted gate substitution below. Reload the repaired BENCH export in a future session to inspect its full graph.</div>';return}if(!c){$('circuitCanvas').innerHTML='<div class="empty">'+(selectedCircuit==='faulty'?'Load a faulty BENCH file.':'Load a golden reference BENCH file.')+'</div>';return}const gates=c.gates||[],depth={},byDepth={};for(const g of gates){depth[g.output]=1+Math.max(0,...g.inputs.map(x=>depth[x]||0));(byDepth[depth[g.output]]??=[]).push(g)}const maxD=Math.max(1,...Object.keys(byDepth).map(Number)),pos={};(c.inputs||[]).forEach((x,i)=>pos[x]=[75,75+i*72]);Object.entries(byDepth).forEach(([d,gs])=>gs.forEach((g,i)=>pos[g.output]=[210+(Number(d)-1)*185,75+i*85]));const outX=240+maxD*185;(c.outputs||[]).forEach((x,i)=>{if(!pos[x])pos[x]=[outX,75+i*72]});const width=Math.max(850,outX+180),height=Math.max(380,...Object.values(pos).map(p=>p[1]+90));const suspects=new Set((state.diagnosis?.rankings||[]).slice(0,2).map(x=>x.gate));const paths=new Set((state.diagnosis?.rankings||[]).slice(2).map(x=>x.gate));let svg=`<svg viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img" aria-label="Parsed BENCH circuit">`;
for(const g of gates){const [gx,gy]=pos[g.output];g.inputs.forEach(inp=>{const [sx,sy]=pos[inp]||[75,gy];svg+=`<path class="wire" d="M ${sx+35} ${sy} C ${(sx+gx)/2} ${sy}, ${(sx+gx)/2} ${gy}, ${gx-48} ${gy}"/><text class="wire-label" x="${(sx+gx)/2}" y="${(sy+gy)/2-7}">${esc(inp)}</text>`})}
(c.inputs||[]).forEach(x=>{const [x1,y]=pos[x];svg+=`<circle class="pin" cx="${x1}" cy="${y}" r="18"/><text class="pin-label" x="${x1}" y="${y+4}" text-anchor="middle">${esc(x)}</text>`});
for(const g of gates){const [x,y]=pos[g.output];const cls=[suspects.has(g.output)?'suspect':'',paths.has(g.output)?'path':'',selectedGate===g.output?'selected':''].join(' ');svg+=`<g class="gate ${cls}" data-gate="${esc(g.output)}"><rect x="${x-48}" y="${y-23}" width="96" height="46" rx="8"/><text x="${x}" y="${y+4}" text-anchor="middle">${esc(g.type)}</text><text x="${x}" y="${y+39}" text-anchor="middle" class="wire-label">${esc(g.output)}</text></g>`}
(c.outputs||[]).forEach(x=>{const [x1,y]=pos[x];const driver=gates.find(g=>g.output===x);if(driver){const [dx,dy]=pos[driver.output];svg+=`<path class="wire" d="M ${dx+48} ${dy} L ${x1+20} ${y}"/>`}svg+=`<circle class="output-pin" cx="${x1+43}" cy="${y}" r="20"/><text class="pin-label" x="${x1+43}" y="${y+4}" text-anchor="middle">${esc(x)}</text>`});svg+='</svg>';$('circuitCanvas').innerHTML=svg;$('circuitCanvas').querySelectorAll('.gate').forEach(el=>el.addEventListener('click',()=>{selectedGate=el.dataset.gate;const g=gates.find(x=>x.output===selectedGate);$('gateInspector').textContent=`Output net: ${g.output}\nGate type: ${g.type}\nInput nets: ${g.inputs.join(', ')}\nTopological depth: ${depth[g.output]}`;renderCircuit()}));}
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}

function renderTesterLog() {
    const log = state?.tester_log;
    const results = $('testerResults');

    if (!log) {
        results.innerHTML = '<div class="empty">No tester-log data available.</div>';
        return;
    }

    $('testerFileName').textContent =
        log.filename || 'No tester log loaded';

    $('testerStatus').textContent = log.error
        ? `Error: ${log.error}`
        : log.status || 'Upload a tester CSV to begin.';

    $('testerAnalyzeBtn').disabled =
        log.running || !state.reference || !log.observation_count;

    if (!log.diagnosis) {
        results.innerHTML = log.running
            ? '<div class="empty">Tester-log diagnosis is running...</div>'
            : '<div class="empty">Upload a tester CSV and run diagnosis to see results.</div>';
        return;
    }

    const d = log.diagnosis;
    const r = d.recommendation;

    let html = `
        <h3>Tester-log comparison</h3>
        <div class="metrics">
            <div><b>${d.checked_count}</b><span>Tests checked</span></div>
            <div><b>${d.passed_count}</b><span>Passed</span></div>
            <div><b>${d.failed_count}</b><span>Failed</span></div>
        </div>

        <h3>Measured output comparison</h3>
        <p>Actual outputs below are imported measurements. Expected outputs are simulated from the golden reference.</p>
    `;

    html += d.cases.map(c => `
        <article class="event">
            <h4>Test ${c.test_number} — ${c.passed ? 'PASS' : 'FAIL'}</h4>
            <p><b>Input:</b> ${esc(fmtVector(c.vector))}</p>
            <p><b>Expected (golden simulation):</b> ${esc(fmtVector(c.expected_outputs))}</p>
            <p><b>Actual (measured):</b> ${esc(fmtVector(c.actual_outputs))}</p>
            <p>${c.mismatches.length
                ? 'Mismatched outputs: ' + esc(c.mismatches.join(', '))
                : 'No output mismatches.'}</p>
        </article>
    `).join('');

    html += '<h3>Ranked suspect gates</h3>';

    html += d.rankings.length
        ? d.rankings.map(x => `
            <div class="ranking-item">
                <span>#${x.rank} · ${esc(x.gate)} (${esc(x.gate_type)})</span>
                <b>${x.score}</b>
            </div>
        `).join('')
        : '<div class="empty">No suspect gates ranked.</div>';

    html += `
        <h3>Fault hypotheses</h3>
        <p><b>Generated:</b> ${d.hypotheses.length}</p>
        <p>${d.hypotheses.length
            ? d.hypotheses.map(esc).join('<br>')
            : 'No hypotheses generated.'}</p>

        <h3>Surviving hypotheses</h3>
        <p>${d.remaining_hypotheses.length
            ? d.remaining_hypotheses.map(esc).join('<br>')
            : 'No surviving hypotheses.'}</p>

        <h3>Adaptive next-test recommendation</h3>
        <p><b>Status:</b> ${esc(r.status)}</p>
        <p>${esc(r.reason)}</p>
    `;

    if (r.vector) {
        html += `
            <p><b>Recommended next input:</b>
            ${esc(fmtVector(r.vector))}</p>
        `;
    }

    html += `
        <p><b>Largest predicted partition:</b> ${r.largest_partition}</p>
        <p><b>Separated hypothesis pairs:</b> ${r.separated_pairs}</p>
        <p><b>Candidate vectors evaluated:</b> ${r.candidate_vectors_evaluated}</p>
        <p><b>Prediction simulations:</b> ${r.prediction_simulations}</p>
        <p><b>Candidate pool exhaustive:</b> ${r.candidate_pool_exhaustive ? 'Yes' : 'No'}</p>

        <h4>Predicted outputs for candidate hypotheses</h4>
        <p>These are simulation predictions, NOT actual chip measurements.</p>
    `;

    html += Object.entries(r.predicted_outputs || {}).map(([label, outputs]) => `
        <article class="event">
            <b>${esc(label)}</b>
            <p>${esc(fmtVector(outputs))}</p>
        </article>
    `).join('') || '<div class="empty">No prediction signatures available.</div>';

    results.innerHTML = html;
}
refresh();
