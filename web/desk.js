"use strict";
const $=id=>document.getElementById(id);
const {clamp, analyze, shared, match, peakAt, autoAlign, demoTakes}=AudioDesk;
let tracks=[null,null], region={skips:[0,0],length:0}, gains=[1,1], offset=0;
let ctx, nodes=[], playing=false, selected=0, head=0, anchor=0, startAt=0, generation=0;
let loopIn=0, loopOut=0, looping=false, gesture=null, frame=0, pendingPlay=0;
const loadVersion=[0,0];
try{$("shortcuts").checked=localStorage.getItem("take-two-shortcuts")!=="off";}catch{}
$("shortcuts").onchange=()=>{try{localStorage.setItem("take-two-shortcuts",$("shortcuts").checked?"on":"off");}catch{}};
function stamp(seconds,precise=true){
  const ticks=Math.max(0,Math.round(seconds*(precise?100:1)));
  const s=precise?Math.floor(ticks/100):ticks;
  return Math.floor(s/60)+":"+String(s%60).padStart(2,"0")+(precise?"."+String(ticks%100).padStart(2,"0"):"");
}
const say=message=>{$("feedback").textContent=message;};
function monitorGain(k){return selected===2?(k===0?-.5:.5)*gains[k]:k===selected?gains[k]:0;}
function audioContext(){if(!ctx)ctx=new AudioContext();return ctx;}
function position(){
  if(!playing)return head;
  const raw=anchor+Math.max(0,ctx.currentTime-startAt);
  if(looping&&loopOut>loopIn&&raw>=loopOut)return loopIn+(raw-loopIn)%(loopOut-loopIn);
  return clamp(raw,0,region.length);
}
function displayPosition(){
  const now=position(), p=region.length?now/region.length:0;
  $("cursor").style.left="calc("+p*100+"% - "+p*2+"px)";
  $("readout").textContent=stamp(now);$("plot").setAttribute("aria-valuenow",now.toFixed(2));
  $("plot").setAttribute("aria-valuetext",stamp(now));
}
function animate(){displayPosition();if(playing)frame=requestAnimationFrame(animate);}
function endSources(fade=true){
  generation++;cancelAnimationFrame(frame);
  for(const n of nodes){
    if(!n)continue;
    const {source,volume,edge}=n;
    const cleanup=()=>{source.onended=null;source.disconnect();volume.disconnect();edge.disconnect();};
    if(fade&&ctx.state==="running"){
      const now=ctx.currentTime;
      if(edge.gain.cancelAndHoldAtTime)edge.gain.cancelAndHoldAtTime(now);
      else{const v=edge.gain.value;edge.gain.cancelScheduledValues(now);edge.gain.setValueAtTime(v,now);}
      edge.gain.linearRampToValueAtTime(0,now+.007);
      source.onended=cleanup;
      try{source.stop(now+.008);}catch{cleanup();}
    }else{source.onended=null;try{source.stop();}catch{}cleanup();}
  }
  nodes=[];playing=false;
}
function playbackUI(){
  $("playText").textContent=playing?"Pause":"Play";$("playIcon").textContent=playing?"Ⅱ":"▶";
  $("play").setAttribute("aria-label",playing?"Pause audio":"Play audio");$("lamp").classList.toggle("on",playing);
  displayPosition();
}
function pause(){
  pendingPlay++;head=position();endSources();playbackUI();
}
function startSources(at){
  endSources();
  if(!region.length)return;
  if(looping&&(at<loopIn||at>=loopOut))at=loopIn;
  if(at>=region.length)at=looping?loopIn:0;
  anchor=at;head=at;startAt=ctx.currentTime+.012;
  const serial=generation;
  nodes=tracks.map((track,k)=>{
    if(!track)return null;
    const source=ctx.createBufferSource(), volume=ctx.createGain(), edge=ctx.createGain();
    source.buffer=track.buffer;volume.gain.value=monitorGain(k);
    source.connect(volume).connect(edge).connect(ctx.destination);
    const playLength=region.length-at,fade=Math.min(.006,playLength/3);
    edge.gain.setValueAtTime(0,startAt);edge.gain.linearRampToValueAtTime(1,startAt+fade);
    if(looping){source.loop=true;source.loopStart=region.skips[k]+loopIn;source.loopEnd=region.skips[k]+loopOut;}
    source.start(startAt,region.skips[k]+at);
    if(!looping){
      edge.gain.setValueAtTime(1,startAt+playLength-fade);edge.gain.linearRampToValueAtTime(0,startAt+playLength);
      source.stop(startAt+playLength);
    }
    return {source,volume,edge};
  });
  playing=true;
  const first=nodes.find(Boolean);
  first.source.onended=()=>{if(serial===generation&&playing){endSources(false);head=region.length;playbackUI();}};
  playbackUI();animate();
}
async function togglePlay(){
  if(playing){pause();return;}
  const serial=++pendingPlay;
  try{await audioContext().resume();if(serial===pendingPlay&&region.length)startSources(head);}
  catch{say("Playback could not start. Try pressing Play again.");}
}
function go(to){
  head=clamp(to,0,region.length);
  if(looping&&(head<loopIn||head>=loopOut)){looping=false;loopUI();}
  if(playing){
    if(head>=region.length){endSources();playbackUI();}
    else startSources(head);
  }else displayPosition();
}
function applyGains(){
  if(!playing)return;
  const now=ctx.currentTime;
  nodes.forEach((node,k)=>{
    if(!node)return;
    const p=node.volume.gain;
    if(p.cancelAndHoldAtTime)p.cancelAndHoldAtTime(now);
    else{const value=p.value;p.cancelScheduledValues(now);p.setValueAtTime(value,now);}
    p.linearRampToValueAtTime(monitorGain(k),now+.015);
  });
}
function select(k){
  if(k===2?!tracks.every(Boolean):!tracks[k])return;selected=k;
  [0,1,2].forEach(i=>$("listen"+i).setAttribute("aria-pressed",String(i===k)));applyGains();
}
function gainUI(){
  const both=tracks.every(Boolean), measured=both?match(tracks,region):null;
  gains=($("match").checked&&measured)?measured:[1,1];$("match").disabled=!both;
  if(!both)$("gainText").textContent="Load both takes to match levels.";
  else if(!$("match").checked)$("gainText").textContent="Both takes play at their original level.";
  else if(!measured)$("gainText").textContent="Too little signal to match. Both gains stay at unity.";
  else{
    const k=measured[0]<measured[1]?0:1,db=20*Math.log10(measured[k]);
    $("gainText").textContent=db>-.05?"Levels already match within 0.1 dB.":(k?"B":"A")+" trimmed "+(-db).toFixed(1)+" dB over the shared passage.";
  }
  applyGains();
}
function loopUI(){
  $("loop").setAttribute("aria-pressed",String(looping));$("loop").textContent=looping?"Loop on":"Loop off";
  $("loopText").textContent=looping||loopIn>0||loopOut<region.length?stamp(loopIn)+" – "+stamp(loopOut):"Drag across the waveforms to loop a phrase.";
  const s=$("selection");s.hidden=!looping||region.length<=0;
  if(!s.hidden){s.style.left=(100*loopIn/region.length)+"%";s.style.width=(100*(loopOut-loopIn)/region.length)+"%";}
}
function restartLoop(wasAt){if(playing)startSources(wasAt);else displayPosition();loopUI();}
function toggleLoop(){
  if(region.length<=0)return;
  const p=position();looping=!looping;
  if(looping&&(p<loopIn||p>=loopOut))head=loopIn;
  restartLoop(looping?headForLoop(p):p);
}
function headForLoop(p){return p<loopIn||p>=loopOut?loopIn:p;}
function mark(isIn){
  if(!region.length)return;
  const p=position(), min=Math.min(.025,region.length);
  if((isIn&&p>loopOut-min)||(!isIn&&p<loopIn+min)){
    say(isIn?"Set the start before the loop end.":"Set the end after the loop start.");return;
  }
  if(isIn)loopIn=p;else loopOut=p;
  looping=true;head=headForLoop(p);restartLoop(head);
}
function setRegion(reset=true){
  region=shared(tracks,offset);
  head=clamp(head,0,region.length);
  if(reset){looping=false;loopIn=0;loopOut=region.length;}
  $("duration").textContent=stamp(region.length);
  $("plot").setAttribute("aria-valuemax",region.length.toFixed(2));
  for(const id of ["play","rewind","loop","markIn","markOut"])$(id).disabled=region.length<=0;
  $("offset").disabled=$("align").disabled=!tracks.every(Boolean);
  $("offset").value=offset;
  [0,1].forEach(k=>{
    const t=tracks[k];$("name"+k).textContent=t?.name||"Drop audio here";$("name"+k).title=t?.name||"";
    $("meta"+k).textContent=t?stamp(t.seconds)+"  ·  "+(t.buffer.numberOfChannels===1?"Mono":t.buffer.numberOfChannels===2?"Stereo":t.buffer.numberOfChannels+" channels"):"Choose a local audio file";
    $("listen"+k).disabled=!t;
  });
  $("session").lastChild.textContent=tracks.some(t=>t?.demo)?" Demo session":" Your session";
  $("listen2").disabled=!tracks.every(Boolean);
  select(selected===2&&tracks.every(Boolean)||tracks[selected]?selected:tracks[0]?0:1);
  gainUI();loopUI();paint();playbackUI();
}
function setOffset(ms){
  if(!Number.isFinite(ms)||!tracks.every(Boolean)){ $("offset").value=offset;return false; }
  ms=Math.round(ms);
  if(shared(tracks,ms).length<=0){$("offset").value=offset;say("That offset leaves no shared audio. The previous value is still in use.");return false;}
  const was=playing, at=position();pause();offset=ms;head=at;setRegion();
  if(was)startSources(head>=region.length?0:head);
  $("alignText").textContent=ms>0?"Skipping "+ms+" ms at the start of B.":ms<0?"Skipping "+(-ms)+" ms at the start of A.":"The starts of A and B coincide.";
  return true;
}
function paint(){
  const canvas=$("waves"),plot=$("plot"),w=plot.clientWidth,h=plot.clientHeight;
  if(!w||!h)return;
  const dpr=Math.min(2,window.devicePixelRatio||1);canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);
  const c=canvas.getContext("2d");c.scale(dpr,dpr);c.clearRect(0,0,w,h);
  const divisions=w<500?4:8;
  $("ruler").replaceChildren(...Array.from({length:divisions+1},(_,i)=>{const el=document.createElement("span");el.textContent=region.length<4?stamp(region.length*i/divisions):stamp(region.length*i/divisions,false);return el;}));
  c.strokeStyle="#2e3c32";c.lineWidth=1;c.beginPath();
  for(let i=0;i<=divisions;i++){const x=Math.min(w-.5,Math.round(w*i/divisions)+.5);c.moveTo(x,0);c.lineTo(x,h);}
  for(let i=0;i<=4;i++){const y=Math.round(h*i/4)+.5;c.moveTo(0,y);c.lineTo(w,y);}c.stroke();
  let top=.001;
  const rows=tracks.map((t,k)=>{
    if(!t||!region.length)return null;
    const peaks=[];
    for(let x=0;x<w;x+=3){
      const p=peakAt(t,region.skips[k]+x/w*region.length,region.skips[k]+Math.min(x+3,w)/w*region.length);
      peaks.push(p);top=Math.max(top,p);
    }
    return peaks;
  });
  rows.forEach((row,k)=>{
    if(!row)return;
    c.fillStyle=k?"#82c9b6":"#e99e70";const center=(k+.5)*h/2;
    row.forEach((p,i)=>{const height=Math.max(0.5,p/top*(h/2-10));c.fillRect(i*3,center-height/2,2,height);});
  });
  displayPosition();
}
async function load(k,file){
  if(!file)return;
  const ver=++loadVersion[k];$("load"+k).textContent="Reading…";
  try{
    const bytes=await file.arrayBuffer(), audio=await audioContext().decodeAudioData(bytes);
    if(ver!==loadVersion[k])return;
    const track=analyze(audio,file.name);
    pause();if(tracks[1-k]?.demo)tracks[1-k]=null;
    tracks[k]=track;selected=tracks[selected]?selected:k;head=0;offset=0;
    $("alignText").textContent="Positive values skip the start of B.";setRegion();
    say(tracks.every(Boolean)?"Both takes are ready. Press A or B while listening.":"Load the other take to compare the two files.");
  }catch{if(ver===loadVersion[k])say("Couldn’t read "+file.name+". Try a WAV, MP3, or another format your browser can play.");}
  finally{if(ver===loadVersion[k])$("load"+k).textContent="Load file";}
}
[0,1].forEach(k=>{
  const picker=$("file"+k), slot=document.querySelector('[data-side="'+k+'"]');
  $("load"+k).onclick=()=>picker.click();picker.onchange=()=>{const file=picker.files[0];picker.value="";load(k,file);};
  $("listen"+k).onclick=()=>select(k);
  slot.ondragover=e=>{e.preventDefault();slot.classList.add("dragging");};
  slot.ondragleave=()=>slot.classList.remove("dragging");
  slot.ondrop=e=>{e.preventDefault();slot.classList.remove("dragging");load(k,e.dataTransfer.files[0]);};
});
const plot=$("plot");
$("listen2").onclick=()=>select(2);
function eventTime(e){const r=plot.getBoundingClientRect();return region.length*clamp((e.clientX-r.left)/r.width,0,1);}
plot.onpointerdown=e=>{if(e.button!==0||!region.length)return;plot.setPointerCapture(e.pointerId);gesture={time:eventTime(e),x:e.clientX,id:e.pointerId};};
plot.onpointermove=e=>{
  if(!gesture||gesture.id!==e.pointerId||Math.abs(gesture.x-e.clientX)<5)return;
  const t=eventTime(e),s=$("selection");s.hidden=false;
  s.style.left=100*Math.min(t,gesture.time)/region.length+"%";s.style.width=100*Math.abs(t-gesture.time)/region.length+"%";
};
plot.onpointerup=e=>{
  if(!gesture||gesture.id!==e.pointerId)return;
  const t=eventTime(e),start=gesture;gesture=null;
  if(Math.abs(e.clientX-start.x)<5||Math.abs(t-start.time)<.025){go(t);loopUI();return;}
  loopIn=Math.min(start.time,t);loopOut=Math.max(start.time,t);looping=true;head=loopIn;restartLoop(loopIn);
};
plot.onpointercancel=()=>{gesture=null;loopUI();};
$("play").onclick=togglePlay;$("rewind").onclick=()=>go(looping?loopIn:0);
$("match").onchange=gainUI;$("loop").onclick=toggleLoop;$("markIn").onclick=()=>mark(true);$("markOut").onclick=()=>mark(false);
$("offset").onchange=e=>{if(setOffset(e.target.valueAsNumber))say("Timing offset applied.");};
$("offset").onkeydown=e=>{if(e.key==="Enter")e.target.blur();};
$("align").onclick=async()=>{
  if(!tracks.every(Boolean))return;
  const pair=[...tracks];$("align").disabled=true;$("alignText").textContent="Comparing attacks in the first 35 seconds…";
  await new Promise(resolve=>setTimeout(resolve,20));
  try{
    if(!pair.every((t,k)=>t===tracks[k]))return;
    const ms=autoAlign(...pair);
    if(ms===null){$("alignText").textContent="No clear match. Enter the offset by ear.";say("Auto-align kept your current offset.");}
    else if(setOffset(ms))say("Auto-aligned the takes at "+ms+" ms.");
  }finally{$("align").disabled=!tracks.every(Boolean);}
};
const guide=$("manual");
$("help").onclick=()=>guide.showModal();$("closeHelp").onclick=()=>guide.close();
document.addEventListener("keydown",e=>{
  if(guide.open||e.ctrlKey||e.metaKey||e.altKey||e.target.matches("input,textarea,select"))return;
  if(e.target===plot){
    const slider={ArrowUp:()=>go(position()+.25),ArrowDown:()=>go(position()-.25),ArrowLeft:()=>go(position()-.25),ArrowRight:()=>go(position()+.25),End:()=>go(region.length),Home:()=>go(0)};
    if(slider[e.code]){e.preventDefault();slider[e.code]();return;}
  }
  if(!$("shortcuts").checked||e.repeat)return;
  if(e.code==="Space"&&e.target.matches("button"))return;
  const action={Space:togglePlay,KeyA:()=>select(0),KeyB:()=>select(1),KeyD:()=>select(2),KeyI:()=>mark(true),KeyO:()=>mark(false),KeyL:toggleLoop,ArrowLeft:()=>go(position()-.25),ArrowRight:()=>go(position()+.25),Home:()=>go(looping?loopIn:0)}[e.code];
  if(action){e.preventDefault();action();}else if(e.key==="?"){e.preventDefault();guide.showModal();}
});
new ResizeObserver(()=>paint()).observe(plot);
requestAnimationFrame(()=>{tracks=demoTakes();setRegion();});
