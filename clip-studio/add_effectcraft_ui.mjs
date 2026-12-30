import fs from 'node:fs';

const htmlPath = new URL('./static/pipeline.html', import.meta.url);
let html = fs.readFileSync(htmlPath, 'utf8');
const marker = '<details class="setup">';
const card = `<section class="card effectcraft-card"><div class="step"><span>03</span><div><p class="eyebrow">MOTION GRAPHICS & COMPOSITING</p><h2>Render an EffectCraft project</h2></div><i id="effectcraftStatus" class="badge">Checking tool…</i></div><p class="copy">Render native EffectCraft compositions to MP4 and bring animated titles, effects, and compositing into the Studio pipeline.</p><label class="drop">EffectCraft project <input id="effectcraftFile" type="file" accept=".ecproj,application/json"><small id="effectcraftFileName">Choose a native .ecproj project · linked footage must remain reachable</small></label><label>Composition name<input id="effectcraftComp" type="text" value="Main" maxlength="80"></label><label>MP4 filename<input id="effectcraftOutput" type="text" value="effectcraft-render.mp4" maxlength="100"></label><button class="primary" id="effectcraftRun">Render composition</button><p class="hint">Requires the EffectCraft CLI. Composition assets are read from their existing local paths.</p><div id="effectcraftResult" class="result hidden"></div></section></div>\n`;
if (!html.includes(marker)) throw new Error('Setup section marker not found');
if (!html.includes('effectcraftStatus')) html = html.replace(marker, card + marker);
html = html.replace('<span class="license">License: GPL-3.0-or-later</span><div><h3>EffectCraft</h3>', '<span class="license">License: GPL-3.0-or-later</span></div><div><h3>EffectCraft</h3>');
html = html.replace('</span></div></div></details><div id="toast"', '</span></div></div></details><div id="toast"');
fs.writeFileSync(htmlPath, html);

const jsPath = new URL('./static/pipeline.js', import.meta.url);
let js = fs.readFileSync(jsPath, 'utf8');
js = js.replace("[['reaStatus',t.rea_video],['scultaStatus',t.sculta]]", "[['reaStatus',t.rea_video],['scultaStatus',t.sculta],['effectcraftStatus',t.effectcraft]]");
js = js.replace("['reaStatus','scultaStatus'].forEach", "['reaStatus','scultaStatus','effectcraftStatus'].forEach");
const append = `\n$('effectcraftFile').addEventListener('change',e=>{$('effectcraftFileName').textContent=e.target.files[0]?.name||'Choose a native .ecproj project · linked footage must remain reachable'});$('effectcraftRun').addEventListener('click',async()=>{const file=$('effectcraftFile').files[0];if(!file){toast('Choose an EffectCraft .ecproj file first.');return}if(file.size>2*1024*1024){toast('EffectCraft project JSON must be 2 MB or smaller.');return}const b=$('effectcraftRun'),result=$('effectcraftResult');b.disabled=true;b.textContent='Rendering locally…';result.classList.remove('hidden');result.textContent='EffectCraft is rendering the selected composition.';try{const project=await file.text();const out=await request('/api/pipeline/effectcraft',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project,composition:$('effectcraftComp').value.trim()||'Main',output_name:$('effectcraftOutput').value.trim()||'effectcraft-render.mp4'})});result.innerHTML='<p>EffectCraft render complete.</p><a href="'+out.video_url+'" download>Download MP4 ↗</a><pre></pre>';result.querySelector('pre').textContent=out.summary||''}catch(err){result.innerHTML='<p class="error"></p>';result.querySelector('p').textContent=err.message}finally{b.disabled=false;b.textContent='Render composition'}});`;
if (!js.includes("$('effectcraftRun')")) js += append;
fs.writeFileSync(jsPath, js);
