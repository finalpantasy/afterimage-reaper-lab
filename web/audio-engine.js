"use strict";
const AudioDesk = (() => {
  const block = 256;
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  function analyze(buffer, name, demo=false) {
    const {length, numberOfChannels, sampleRate} = buffer;
    const count = Math.ceil(length / block);
    const energy = new Float64Array(count+1), peaks = new Float32Array(count);
    for (let c=0;c<numberOfChannels;c++) {
      const data = buffer.getChannelData(c);
      for (let b=0; b<count; b++) {
        let sum=0, peak=peaks[b];
        const end=Math.min(length,(b+1)*block);
        for(let i=b*block;i<end;i++) {const x=data[i]; sum+=x*x; peak=Math.max(peak,Math.abs(x));}
        energy[b+1]+=sum;
        peaks[b]=peak;
      }
    }
    for(let i=1;i<energy.length;i++) energy[i]+=energy[i-1];
    return {buffer, name, demo, energy, peaks, rate:sampleRate, seconds:buffer.duration};
  }
  function energyUntil(track, at) {
    const n=clamp(Math.round(at*track.rate),0,track.buffer.length), b=Math.floor(n/block);
    let sum=track.energy[b];
    for(let c=0;c<track.buffer.numberOfChannels;c++){
      const data=track.buffer.getChannelData(c);
      for(let i=b*block;i<n;i++)sum+=data[i]*data[i];
    }
    return [sum,n];
  }
  function rms(track,start,end){
    const [s,i]=energyUntil(track,start), [e,j]=energyUntil(track,end);
    return Math.sqrt(Math.max(0,e-s)/Math.max(1,(j-i)*track.buffer.numberOfChannels));
  }
  function shared(tracks,ms) {
    const both=tracks.every(Boolean);
    const skips=both?[Math.max(0,-ms/1000),Math.max(0,ms/1000)]:[0,0];
    const durations=tracks.flatMap((t,k)=>t?[t.seconds-skips[k]]:[]);
    return {skips,length:durations.length?Math.max(0,Math.min(...durations)):0};
  }
  function match(tracks,region){
    if(!tracks.every(Boolean)||region.length<=0)return null;
    const levels=tracks.map((t,k)=>rms(t,region.skips[k],region.skips[k]+region.length));
    if(Math.min(...levels)<0.00001)return null;
    const target=Math.min(...levels);
    return levels.map(level=>target/level);
  }
  function peakAt(track, start, end){
    let hi=0;
    const a=clamp(Math.floor(start*track.rate/block),0,track.peaks.length-1);
    const b=clamp(Math.ceil(end*track.rate/block),a+1,track.peaks.length);
    for(let i=a;i<b;i++)hi=Math.max(hi,track.peaks[i]);
    return hi;
  }
  // Positive spectral-energy changes retain most musical attacks even after a gain change.
  function envelope(track, step, maxSeconds){
    const count=Math.floor(Math.min(maxSeconds,track.seconds)/step);
    const out=new Float32Array(count);
    let previous=0;
    for(let i=0;i<count;i++){
      const level=Math.sqrt(Math.max(0,rms(track,i*step,(i+1)*step)));
      out[i]=i?Math.max(0,level-previous):0;
      previous=level;
    }
    return out;
  }
  function similarity(a,b,lag) {
    const start=Math.max(0,-lag), end=Math.min(a.length,b.length-lag);
    if(end-start<Math.max(100,Math.min(a.length,b.length)*.50))return -1;
    let aa=0,bb=0,ab=0,sa=0,sb=0;
    for(let i=start;i<end;i++){
      const x=a[i],y=b[i+lag];aa+=x*x;bb+=y*y;ab+=x*y;sa+=x;sb+=y;
    }
    const n=end-start;
    return (ab-sa*sb/n)/Math.sqrt(Math.max(1e-20,(aa-sa*sa/n)*(bb-sb*sb/n)));
  }
  function autoAlign(a,b){
    const rough=.005, span=35, ea=envelope(a,rough,span), eb=envelope(b,rough,span);
    const scores=[];
    for(let k=-400;k<=400;k++)scores.push({k,v:similarity(ea,eb,k)});
    scores.sort((x,y)=>y.v-x.v);
    const top=scores[0], other=scores.find(x=>Math.abs(x.k-top.k)>4);
    if(top.v<.38||top.v-(other?.v||0)<.035)return null;
    const fa=envelope(a,.001,15),fb=envelope(b,.001,15);
    let ms=top.k*5, best=-1;
    for(let k=Math.max(-2000,top.k*5-5);k<=Math.min(2000,top.k*5+5);k++){
      const v=similarity(fa,fb,k);
      if(v>best){ms=k;best=v;}
    }
    return best>.24?ms:top.k*5;
  }
  function demoTakes(){
    const rate=24000, beat=.48, length=Math.ceil(rate*(32*beat+1.5));
    const roots=[50,46,53,48,50,43,46,45];
    const chords=[[0,3,7,12],[0,4,7,14],[0,4,7,12],[0,4,7,14],[0,3,7,15],[0,3,7,12],[0,4,7,14],[0,4,7,12]];
    return [0,1].map(take=>{
      const buffer=new AudioBuffer({length,numberOfChannels:2,sampleRate:rate});
      const left=buffer.getChannelData(0),right=buffer.getChannelData(1);
      let index=0;
      function note(midi,start,strength,decay,pan){
        const freq=440*2**((midi-69)/12), first=Math.round(start*rate), total=Math.min(length-first,Math.ceil(decay*5*rate));
        const angle=2*Math.PI*freq/rate;
        for(let i=0;i<total;i++){
          const t=i/rate, phase=angle*i;
          const damp=Math.exp(-t/decay)*(1-Math.exp(-t/.006));
          const color=Math.exp(-t/(decay*.45));
          const x=strength*damp*(Math.sin(phase)+.29*Math.sin(2.001*phase)*color+(take?.25:.08)*Math.sin(3.002*phase)*color+(take?.14:.035)*Math.sin(4.004*phase)*color);
          left[first+i]+=x*(1-pan);right[first+i]+=x*pan;
        }
      }
      for(let bar=0;bar<8;bar++){
        const root=roots[bar],ch=chords[bar],base=bar*4*beat;
        note(root-12,base,.21,1.05,.46);
        for(const [j,tone] of [0,2,1,3,2,1].entries()){
          const when=base+[0,.75,1.5,2,2.75,3.5][j]*beat+.012;
          note(root+12+ch[tone],when,(.18+.024*Math.sin(++index*1.7))*(take?1.25:1),.47+.08*(j%3),.36+.07*tone);
        }
      }
      return analyze(buffer,take?"Brighter hammers":"Felt piano",true);
    });
  }
  return {clamp,analyze,shared,match,peakAt,autoAlign,demoTakes,rms};
})();
