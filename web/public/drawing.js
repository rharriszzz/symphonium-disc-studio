'use strict'

// One drawing moves between the compact button and the enlarged view.
// Coordinates come from the top-face cut layout. SVG's y axis points down.
function createDiscView($, redraw) {
  const dialog = $('inspector')
  const svgNS = 'http://www.w3.org/2000/svg'
  const element = (tag,attrs,parent) => {
    const node = document.createElementNS(svgNS,tag)
    for(const [attr,value] of Object.entries(attrs)) node.setAttribute(attr,value)
    if(parent) parent.append(node)
    return node
  }
  const drawing = element('svg',{viewBox:'-3.72 -3.85 7.44 7.53','aria-hidden':'true'})
  const defs = element('defs',{},drawing)
  const brass = element('linearGradient',{id:'brass',x1:0,y1:0,x2:1,y2:0.65},defs)
  for(const [offset,color] of [[0,'#af7436'],[.18,'#f2c77c'],[.33,'#ffe6a8'],[.55,'#dca355'],[.75,'#f6cf84'],[1,'#c3843e']]){
    element('stop',{offset,'stop-color':color},brass)
  }
  const faceR=discs.diameter/2
  const circle=(parent,r,fill,attrs={})=>element('circle',{r,fill,...attrs},parent)
  const ring=(parent,r,color,width)=>circle(parent,r,'none',{stroke:color,'stroke-width':width})
  // Keep the reflection stationary and rotate the cut pattern through the light.
  circle(drawing,faceR,'url(#brass)')
  ring(drawing,faceR-.009,'#ffecb4',.018)
  for(const r of discs.tracks) ring(drawing,r,'#68420c26',.007)
  const rotor=element('g',{fill:'#092d32'},drawing)
  const drive=element('g',{class:'drive'},rotor)
  for(const vertices of discs.drive)element('polygon',{points:vertices.map(v=>v.join(',')).join(' ')},drive)
  const music=element('g',{class:'music'},rotor)
  // Printed center label sits wholly within the innermost track.
  circle(rotor,.765,'#164547')
  ring(rotor,.725,'#ffe7a5',.014)
  ring(rotor,.665,'#efbc75',.009)
  ring(rotor,.215,'#f4cf85',.028)
  for(let i=0;i<16;i++){
    element('path',{d:'M0 -.31 L.04 -.45 L0 -.61 L-.04 -.45 Z',fill:i%2?'#c79d60':'#ffe1a0',transform:'rotate('+i*22.5+')'},rotor)
  }
  circle(rotor,discs.center/2,'#092d32')
  // At release the trailing edge on each pitch circle meets this line.
  const reader=element('g',{transform:'translate('+(-discs.travel)+' 0)'},drawing)
  element('path',{d:'M0 -.84V-3.27',stroke:'#0b3e41','stroke-width':.027,opacity:.82},reader)
  element('path',{d:'M-.135 -3.78 H.135 L0 -3.5 Z',fill:'#fff5d9'},reader)
  const strikes=element('g',{},reader)
  const lights=discs.tracks.map(r=>circle(strikes,.041,'#f9ffff',{cy:-Math.sqrt(r*r-discs.travel**2),stroke:'#00645b','stroke-width':.027,visibility:'hidden'}))
  let lastKey, currentLayout, holes=[], lit=new Set()

  // Map absolute audio time to the position of the rigid disc. The recording
  // uses one fitted phase curve, while the scale test stops after one turn.
  function discTime(seconds){
    const {clock,step,stop}=currentLayout
    if(stop)return Math.min(seconds,stop)
    if(!clock)return seconds
    const x=seconds/step
    const i=Math.min(Math.floor(x),clock.length-2)
    return clock[i]+(x-i)*(clock[i+1]-clock[i])
  }

  function rotate(seconds,clock){
    if(!currentLayout)return
    if(dialog.open){
      $('discSeek').value=seconds
      $('discElapsed').textContent=clock
    }
    const turn=currentLayout.turn ?? discs.turn
    const phase=discTime(seconds)%turn
    // The CAD starts at +230 degrees. Orient it upward at zero, then rotate CCW.
    rotor.setAttribute('transform','rotate('+(discs.start-90-360*phase/turn)+')')
    const next=new Set()
    if(currentLayout.strikes){
      // Every strike uses the same phase curve as the audio renderer.
      for(const [time,index] of currentLayout.strikes){
        if(time>seconds)break
        if(seconds-time<.115)next.add(holes[index])
      }
    }else{
      const time=currentLayout.stop?seconds:phase
      for(const hole of holes){
        const dt=time-hole.time
        if(dt>=0 && dt<.115)next.add(hole)
      }
    }
    for(const hole of lit)if(!next.has(hole)){
      hole.node.removeAttribute('fill')
      lights[hole.track-1].setAttribute('visibility','hidden')
    }
    for(const hole of next)if(!lit.has(hole)){
      hole.node.setAttribute('fill','#fff')
      lights[hole.track-1].setAttribute('visibility','visible')
    }
    lit=next
  }
  function select(key,title,version,duration,playing,end){
    $('discPlay').textContent=playing?'Pause':'Play'
    if(key===lastKey && title===$('discTitle').textContent && version===$('discVersion').textContent)return
    $('discTitle').textContent=title
    $('discVersion').textContent=version
    lastKey=key
    currentLayout=discs.layouts[key]
    $('enlarge').hidden=!currentLayout
    $('overlap').hidden=true
    music.replaceChildren()
    for(const light of lights)light.setAttribute('visibility','hidden')
    lit.clear()
    holes=[]
    $('openingChord').hidden=true
    $('openingChord').textContent=''
    if(!currentLayout){
      if(dialog.open)dialog.close()
      drawing.remove()
      return
    }
    const layout=currentLayout
    const opening=layout.strikes ? [] : layout.holes.filter(([time])=>time===0).map(([,track])=>discs.names[track-1])
    if(opening.length>1){
      $('openingChord').hidden=false
      $('openingChord').textContent='Opening chord · '+opening.join(' + ')
    }
    const warn=layout.collisions.length
    const conflicts=new Set(layout.collisions.flat())
    const sizes=new Set()
    holes=layout.holes.map(([time,track,cx,cy,diameter],i)=>{
      sizes.add(diameter)
      const node=element('circle',{cx,cy,r:diameter/2},music)
      if(conflicts.has(i)){
        element('circle',{cx,cy,r:diameter/2+.018,fill:'none',stroke:'#b91d23','stroke-width':.034},music)
      }
      return {time,track,node}
    })
    const diameters=[...sizes].sort((a,b)=>a-b).map(x=>x.toFixed(3))
    $('discHint').textContent=layout.strikes
      ? 'All 303 reconstructed strikes follow one fitted rotation. Each hole lights as its trailing edge reaches the line.'
      :layout.stop
        ? 'The disc stops after one turn so the final tine can ring out.'
        : 'Each hole lights when its trailing edge reaches the modeled release line.'
    if(opening.length>1)$('discHint').textContent=$('openingChord').textContent+'. '+$('discHint').textContent
    $('discSeek').max=duration-.001
    $('discEnd').textContent=end
    $('discInfo').textContent=holes.length+' holes · '+diameters.join(' / ')+' in diameter'+
      (layout.joined?' · Joined openings on separate wheels':warn?'':' · '+layout.gap.toFixed(2)+' mm minimum gap')
    if(layout.reset && !warn){
      const {mm,ms,tighter}=layout.reset
      $('discInfo').textContent+=' · Same-wheel minima '+mm.toFixed(2)+' mm / '+ms.toFixed(0)+' ms'+
        (tighter?' · Tighter than factory samples. Reset untested.':'')
    }
    for(const label of [$('overlap'),$('discWarning')]){
      label.hidden=!warn
      label.textContent=warn?(warn+' same-wheel '+(warn===1?'overlap':'overlaps')+
        ' marked in red. Largest overlap '+Math.abs(layout.gap).toFixed(3)+' mm.'):''
    }
    $('enlarge').setAttribute('aria-label','Enlarge disc for '+title+', '+version+', '+holes.length+' music holes')
    ;(dialog.open?$('largeDisc'):$('smallDisc')).append(drawing)
  }
  $('enlarge').onclick=()=>{
    if(!currentLayout)return
    $('largeDisc').append(drawing)
    dialog.showModal()
    redraw()
  }
  $('closeDisc').onclick=()=>dialog.close()
  dialog.onclose=()=>{
    if(currentLayout)$('smallDisc').append(drawing)
    redraw()
  }
  return {select,rotate}
}
