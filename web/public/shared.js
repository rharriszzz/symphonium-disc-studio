'use strict'

// A fragment stays out of resource URLs. Send it only to the two scoped routes.
;(async()=>{
  const status=document.getElementById('sharedStatus')
  const token=location.hash.slice(1)
  const invalid=()=>{status.textContent='This listening link is incomplete or invalid. Open the full link, including everything after #.'}
  window.addEventListener('hashchange',()=>location.reload())
  if(!/^[a-f0-9]{64}$/.test(token))return invalid()
  try{
    const res=await fetch('/shared/piece',{headers:{'X-Piece-Link':token},redirect:'error',cache:'no-store'})
    if(res.status===404)return invalid()
    if(!res.ok)throw Error()
    const {piece,discs,durations}=await res.json()
    Object.assign(window,{pieces:[piece],discs,durations})
    document.title=piece.title+' · Symphonium'
    const credits=document.querySelector('.credits')
    credits.textContent=piece.group==='Factory discs'
      ? 'A simulation of an original Mr. Christmas disc.'
      : 'Arranged for the Holiday Symphonium by ChatGPT under the direction of the site’s owner.'
    if(piece.tracks.some(t=>t.comparison || t.kind==='Piano'))
      credits.append(' Piano samples by Tim Brechbill and David Bolton (TimGM6mb).')
    const adapted=piece.sources?.find(([label])=>label.endsWith(' · CC BY 3.0'))
    if(adapted){
      const license=document.createElement('a')
      license.href='https://creativecommons.org/licenses/by/3.0/'
      license.textContent='CC BY 3.0'
      credits.append(' Adapted for the comb from '+adapted[0].split(' · CC BY')[0]+', ',license,'.')
    }
    const script=document.createElement('script')
    script.src='/player.js'
    script.onload=()=>{
      if(!document.getElementById('heading').textContent)return failed()
      status.textContent='Shared piece'
      document.body.classList.add('ready')
    }
    script.onerror=failed
    document.head.append(script)
  }catch{failed()}
  function failed(){status.textContent='Could not open this piece. Check your connection and reload the page.'}
})()
