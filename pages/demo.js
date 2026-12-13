'use strict'
const $ = id => document.getElementById(id)
function mark(parent, tag, attrs){
  const node=document.createElementNS('http://www.w3.org/2000/svg',tag)
  for(const [k,v] of Object.entries(attrs))node.setAttribute(k,v)
  $(parent).append(node)
  return node
}
for(const r of disc.tracks)mark('rings','circle',{r,stroke:'#67440d40','stroke-width':.007,fill:'none'})
for(const vertices of disc.drive)mark('teeth','polygon',{points:vertices.map(p=>p.join(',')).join(' ')})
const holes=disc.holes.map(([time,track,cx,cy,d])=>({
  time,track,node:mark('holes','circle',{cx,cy,r:d/2})
}))
for(let i=0;i<16;i++)mark('rosette','path',{
  d:'M0 -.22 Q-.14 -.4 0 -.66 Q.14 -.4 0 -.22Z',
  fill:i%2?'#d59d48':'#ffe3a0',transform:'rotate('+i*22.5+')'
})
$('spindle').setAttribute('r',disc.center/2)
$('reader').setAttribute('transform','translate('+(-disc.travel)+' 0)')
const lights=disc.tracks.map(r=>mark('lights','circle',{
  r:.047,cy:-Math.sqrt(r*r-disc.travel**2),fill:'white',stroke:'#103f3c','stroke-width':.025,visibility:'hidden'
}))

let key='54',frame
const clock=t=>'0:'+String(Math.floor(t)).padStart(2,'0')
function draw(){
  cancelAnimationFrame(frame)
  const t=audio.now()
  $('elapsed').textContent=clock(t)
  $('seek').value=t
  $('seek').setAttribute('aria-valuetext',clock(t)+' of 0:28')
  // Match the CAD orientation and release times used by the Listening Room.
  $('rotor').setAttribute('transform','rotate('+(disc.start-90-360*t/disc.turn)+')')
  const active=new Set()
  for(const hole of holes){
    const lit=key==='54' && t>=hole.time && t-hole.time<.115
    if(lit)active.add(hole.track)
    if(lit===hole.lit)continue
    hole.lit=lit
    if(lit)hole.node.setAttribute('fill','white')
    else hole.node.removeAttribute('fill')
  }
  lights.forEach((light,i)=>{
    const visibility=active.has(i+1)?'visible':'hidden'
    if(light.getAttribute('visibility')!==visibility)light.setAttribute('visibility',visibility)
  })
  if(audio.playing)frame=requestAnimationFrame(draw)
}
function paint(){
  $('play').disabled=audio.busy
  $('label').textContent=audio.playing?'Pause':'Play'
  $('symbol').setAttribute('d',audio.playing?'M4 2H8V18H4Z M12 2H16V18H12Z':'M5 2L18 10L5 18Z')
  $('status').textContent=audio.busy?'':audio.message
  for(const id of ['box','piano'])$(id).setAttribute('aria-pressed',(key==='54')===(id==='box'))
  draw()
}
const audio=createPlayback({
  async load(name,signal){
    const response=await fetch(name+'.mp3',{signal})
    if(!response.ok)throw Error('HTTP '+response.status)
    return response.arrayBuffer()
  },
  changed:paint,ended:paint
})
function start(offset){audio.play({key,offset,duration:disc.turn,loop:false,join:false})}
function switchTo(next){
  if(key===next)return
  key=next
  if(audio.active)start(audio.now())
  else paint()
}
$('play').onclick=()=>{if(audio.playing){audio.pause();paint()}else start(audio.now())}
$('box').onclick=()=>switchTo('54')
$('piano').onclick=()=>switchTo('54p')
let resume=false
$('seek').oninput=()=>{
  if(audio.active){resume=true;audio.pause()}
  audio.seek(Number($('seek').value))
  paint()
}
$('seek').onchange=()=>{if(resume)start(audio.now());resume=false}
installAudioDiagnostics(audio,()=>key,start)
paint()
