'use strict'
const $ = name => document.getElementById(name)
const narrow = matchMedia('(max-width:860px)')
const fold = value => value.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,' ').trim()
const fmt = sec => Math.floor(sec/60)+':'+String(Math.floor(sec%60)).padStart(2,'0')
const full=document.body?.dataset?.collection==='full'
const shared=document.body?.dataset?.collection==='piece'
const pieceToken=shared ? location.hash.slice(1) : ''
const originals=new Set((document.body?.dataset?.originals||'').split(' '))
const factory = 'Factory discs'
const params = new URLSearchParams(location.search)
const collections = {factory, tests:'Tests', 'bach-grieg':'Bach & Grieg'}
function matches(p){
  if(group==='picks')return p.star
  return !group||p.group===group
}
let group = Object.hasOwn(collections,params.get('collection')) ? collections[params.get('collection')] : ''
if(!pieces.some(matches))group=''
const requested=params.get('track')
let selected = pieces.findIndex(p=>matches(p)&&p.tracks.some(t=>t.k===requested))
// A private bookmark can arrive before the listener has signed in. Preserve
// the requested selection through sign-in without asking for private metadata.
const validKey = key => /^[A-Za-z0-9_-]{1,100}$/.test(key || '')
const pendingLink = $('signin') && (params.get('collection')==='factory' || (selected<0 && validKey(requested)))
let opening=true
if(pendingLink)$('accessNote').textContent='This link is outside the public collection. Sign in if you have access.'
if(selected<0)selected=Math.max(0,pieces.findIndex(p=>group ? matches(p) : p.tracks.some(t=>t.k===(document.body?.dataset?.default||'54'))))
let variant=pieces[selected].tracks.findIndex(t=>t.k===requested)
let piano=variant>=0 && params.get('piano')==='1' && pieces[selected].tracks[variant].comparison
if(variant<0)variant=0
let pairKey=null
function syncURL(){
  if(shared)return
  const url=new URL(location.href)
  const collection=Object.keys(collections).find(k=>collections[k]===group)
  if(collection)url.searchParams.set('collection',collection)
  else url.searchParams.delete('collection')
  if(matches(pieces[selected]))url.searchParams.set('track',current().k)
  else url.searchParams.delete('track')
  if(piano && matches(pieces[selected]))url.searchParams.set('piano','1')
  else url.searchParams.delete('piano')
  const login=$('signin')
  if(login){
    const back=new URLSearchParams()
    const source=opening ? params : url.searchParams
    const filter=source.get('collection')
    if(Object.hasOwn(collections,filter))back.set('collection',filter)
    if(validKey(source.get('track'))){
      back.set('track',source.get('track'))
      if(source.get('piano')==='1')back.set('piano','1')
    }
    login.href='/signin-with-chatgpt?return_to='+encodeURIComponent(back.size ? '/?'+back : '/')
  }
  if(opening && pendingLink)return
  if(pendingLink)$('accessNote').textContent='Private access is by invitation.'
  if(url.href!==location.href)history.replaceState(null,'',url.href)
}
let join=false, repeat=false, dragging=false
let shown=[], queue=[], step=0
const current = () => pieces[selected].tracks[variant]
const id = () => piano ? current().pianoKey || current().k+'p' : current().k
const now = () => audio.now()
const labels = {'Études':'Chopin · Études','Preludes':'Chopin · Preludes'}
const groups=new Set(pieces.map(p=>p.group))
for(const g of new Set([factory,...groups]))if(groups.has(g)) $('group').add(new Option(labels[g]||g,g))

function filter(){
  const words=fold($('search').value).split(' ').filter(Boolean)
  shown=[]
  $('all').setAttribute('aria-pressed',!group)
  $('picks').setAttribute('aria-pressed',group==='picks')
  $('group').value=group==='picks'?'':group
  $('group').classList.toggle('active',!!$('group').value)
  syncURL()
  const list=$('list')
  list.replaceChildren()
  let section=''
  pieces.forEach((p,i)=>{
    if(!matches(p))return
    const text=fold([p.by,p.title,p.tag,p.group,...p.tracks.map(t=>t.title)].join(' '))
    if(!words.every(w=>text.includes(w)))return
    shown.push(i)
    if(p.group!==section){
      section=p.group
      const heading=document.createElement('h3')
      heading.textContent=labels[section]||section
      list.append(heading)
    }
    const b=document.createElement('button')
    b.dataset.i=i
    b.setAttribute('aria-pressed',selected===i)
    b.textContent=(p.star?'★ ':'')+p.title
    const sub=document.createElement('span')
    sub.textContent=(['Études','Preludes'].includes(p.group)?p.tag:p.by)+(p.tracks.length>1?' · '+p.tracks.length+' versions':'')
    b.append(sub)
    b.onclick=()=>select(i,0)
    list.append(b)
  })
  if(!shown.length)list.textContent='No matches. Try another title or select All.'
  const musicCount=shown.filter(i=>pieces[i].group!=='Tests').length
  $('count').textContent=shown.length===pieces.length?musicCount+' pieces + tests':
    group===factory?shown.length+(shown.length===1?' disc':' discs'):shown.length+' results'
  list.scrollTop=0
  queueButton()
}
function playlist(){
  const music=shown.filter(i=>pieces[i].group!=='Tests')
  return music.length?music:shown
}
function queueButton(){
  const n=playlist().length
  $('queue').disabled=!n&&!queue.length
  $('queue').textContent=queue.length?'End playlist':n===1?'Play selection':n?'Play all '+n+' pieces':'No matches'
}
const view = createDiscView($, () => tick())
let frame = 0
function tick(){
  cancelAnimationFrame(frame)
  const sec=dragging ? +$('seek').value : now()
  if(!dragging) $('seek').value=sec
  $('elapsed').textContent=fmt(sec)
  view.rotate(sec,fmt(sec))
  if(audio.playing && !dragging)frame=requestAnimationFrame(tick)
}
function showSources(p,t){
  const links=t.sources || p.sources || []
  const start=p.videoStarts?.[t.k] ?? p.videoStarts?.default
  for(const target of [$('sources'),$('discSources')]){
    target.replaceChildren()
    for(const [label,url] of links){
      const a=document.createElement('a')
      const cue=start && label.startsWith('YouTube · ')
      a.href=cue ? url+'&t='+start+'s' : url
      a.textContent=label+(cue?' · '+fmt(start):'')
      a.target='_blank';a.rel='noopener';a.onclick=pause
      target.append(a)
    }
  }
}
// A piece change must never leave the previous piece's URL on screen.
function resetSharePanel(piece){
  if(!full)return
  const panel=$('sharePiece')
  if(!panel || panel.dataset.first===piece.tracks[0].k)return
  const first=piece.tracks[0].k
  panel.dataset.first=first
  panel.hidden=piece.group==='Tests'
  panel.open=false
  const input=$('pieceURL'), status=$('linkStatus'), button=$('getLink')
  $('shareTitle').textContent=piece.title+' · '+piece.tracks.length+(piece.tracks.length===1?' version':' versions')
  input.value=''
  status.textContent=''
  $('linkResult').hidden=true
  button.disabled=button.hidden=false
  button.onclick=async()=>{
    button.disabled=true
    status.textContent='Preparing link…'
    try{
      const r=await fetch('/members/share/'+encodeURIComponent(first),{
        method:'POST',headers:{'X-Share-Piece':'1'},redirect:'error',cache:'no-store'
      })
      const path=await r.text()
      if(panel.dataset.first!==first)return
      if(!r.ok || !/^\/listen#[0-9a-f]{64}$/.test(path))throw Error()
      input.value=location.origin+path
      button.hidden=true
      $('linkResult').hidden=false
      status.textContent=''
    }catch{
      if(panel.dataset.first===first){
        button.disabled=false
        status.textContent='Could not get a link. Check your sign-in and connection, then try again.'
      }
    }
  }
  $('copyLink').onclick=async()=>{
    try{
      await navigator.clipboard.writeText(input.value)
      if(panel.dataset.first===first)status.textContent='Link copied.'
    }catch{
      if(panel.dataset.first!==first)return
      input.focus()
      input.select()
      status.textContent='Select Copy to copy the highlighted link.'
    }
  }
}
function title(){
  const p=pieces[selected],t=current()
  syncURL()
  const next=t.rhythm ? p.tracks.findIndex(x=>x.k===t.earlier) :
    p.tracks.findIndex(x=>pairKey ? x.k===pairKey : x.earlier===t.k)
  const alt=$('alternate')
  alt.hidden=next<0
  if(next>=0){
    alt.textContent=t.rhythm?'Hear earlier take':'Hear restored rhythm'
    alt.onclick=()=>{
      const phase=now()/durations[id()]
      pairKey=t.rhythm?t.k:null
      queue=[];variant=next;piano=false;join=false
      title();start(phase*durations[id()])
    }
  }
  $('by').textContent=p.group===factory ? factory : p.by
  $('heading').textContent=p.title
  $('sub').textContent=p.tag
  $('body').textContent=t.body
  $('facts').textContent=t.spec
  $('versionLabel').textContent=p.tracks.length>1?'Versions ('+p.tracks.length+')':'Version'
  $('versions').replaceChildren(...p.tracks.map((t,j)=>new Option(t.title,j)))
  $('versions').value=variant
  $('versions').disabled=p.tracks.length===1
  showSources(p,t)
  resetSharePanel(p)
  $('links').replaceChildren()
  const cues=discs.layouts[t.k]?.cues
  $('practice').hidden=!cues
  $('cues').replaceChildren()
  for(const [bar,note,time] of cues||[]){
    const b=document.createElement('button')
    b.textContent='Bar '+bar+' · '+note
    b.onclick=()=>{queue=[];join=false;start(Math.max(0,time-.8))}
    $('cues').append(b)
  }
  for(const [label,url] of p.links){
    const a=document.createElement('a')
    a.href=url;a.target='_blank';a.rel='noopener';a.textContent=label
    a.onclick=pause
    $('links').append(a)
  }
  document.querySelectorAll('nav button').forEach(b=>b.setAttribute('aria-pressed',+b.dataset.i===selected))
}
function paint(){
  $('kind').textContent=piano?'Piano':current().kind
  $('play').textContent=audio.playing?'Pause':audio.busy?'Starting…':'Play'
  $('play').disabled=audio.busy
  $('compare').hidden=!current().comparison
  $('compare').textContent=piano?'Music box':'Piano'
  $('repeat').setAttribute('aria-pressed',repeat)
  $('join').setAttribute('aria-pressed',join)
  $('seek').max=durations[id()]-.001
  $('end').textContent=fmt(durations[id()]+.05)
  $('discStatus').textContent=$('status').textContent=audio.message || (join?'Playing across the join':queue.length?'Piece '+(step+1)+' of '+queue.length:'')
  queueButton()
  view.select(id(),pieces[selected].title,current().title,durations[id()],audio.playing,fmt(durations[id()]+.05))
  $('discPlay').disabled=audio.busy
  $('discPlay').textContent=$('play').textContent
  tick()
}
function pause(){
  audio.pause()
  join=false
  paint()
}
function select(i,j,fromQueue=false){
  if(!fromQueue)queue=[]
  dragging=false;selected=i;variant=j;piano=false;join=false
  pairKey=null
  title()
  start(0)
  if(narrow.matches&&(!fromQueue||!step))$('player').scrollIntoView({block:'start'})
}
const audio = createPlayback({
  async load(key, signal){
    const file=originals.has(key)?'original-'+key:key
    const response = shared
      ? await fetch('/shared/audio/'+encodeURIComponent(key)+'.mp3',{
          signal,headers:{'X-Piece-Link':pieceToken},redirect:'error',cache:'no-store'
        })
      : await fetch('audio/'+file+'.mp3', {signal})
    if(!response.ok)throw Error('HTTP '+response.status+'. Check your connection.')
    return response.arrayBuffer()
  },
  changed:paint,
  ended(){
    join=false
    if(step+1<queue.length){select(queue[++step],0,true);return}
    queue=[];paint()
  }
})
function start(t){
  audio.play({key:id(),offset:t,startDelay:piano?0:current().startDelay,duration:durations[id()],loop:repeat,join})
}
installAudioDiagnostics(audio,id,start)
$('play').onclick=()=>{
  if(audio.busy)return
  if(audio.playing)pause();else start(now())
}
$('compare').onclick=()=>{
  const t=now()
  piano=!piano;queue=[];join=false
  syncURL()
  const target=t%durations[id()]
  if(audio.active)start(target);else{audio.seek(target);paint()}
}
$('restart').onclick=()=>{queue=[];join=false;start(0)}
$('join').onclick=()=>{queue=[];join=true;repeat=false;start(durations[id()]-4)}
$('repeat').onclick=()=>{
  queue=[];repeat=!repeat
  if(join){join=false;start(now());return}
  audio.loop(repeat)
  paint()
}
$('queue').onclick=()=>{
  if(queue.length){queue=[];pause();return}
  queue=playlist();step=0;repeat=false
  if(queue.length)select(queue[0],0,true)
}
for(const slider of [$('seek'),$('discSeek')]){
  slider.oninput=()=>{
    dragging=true
    $('seek').value=slider.value
    tick()
  }
  slider.onchange=()=>{
    dragging=false;join=false
    const t=+slider.value
    if(audio.active)start(t);else{audio.seek(t);paint()}
  }
}
$('discPlay').onclick=()=>$('play').click()
$('versions').onchange=e=>select(selected,+e.target.value)
$('search').oninput=filter
$('search').onkeydown=e=>{if(e.key==='Enter'&&shown.length){e.target.blur();select(shown[0],0)}}
$('group').onchange=e=>{group=e.target.value;filter()}
$('picks').onclick=()=>{group='picks';$('search').value='';filter()}
$('all').onclick=()=>{group='';$('search').value='';filter()}
$('browse').onclick=()=>$('library').scrollIntoView()
filter();title();paint()
opening=false

// Tell other open tabs as soon as the user signs out. Also recheck the
// gateway when a tab regains focus after a sign-out elsewhere.
if(document.body){
  const channel=typeof BroadcastChannel==='function' ? new BroadcastChannel('room-session') : null
  let leaving=false, check=null
  function clearPlayer(){
    if(leaving)return
    leaving=true
    queue=[]
    audio.reset()
    history.replaceState(null,'','/public')
    document.body.replaceChildren()
  }
  function leave(){
    if(leaving)return
    clearPlayer()
    location.replace('/public')
  }
  function revalidate(){
    if(leaving || check || document.hidden)return
    check=fetch('/session',{cache:'no-store',redirect:'error'})
      .then(async r=>{if(!r.ok || await r.text()!=='member')leave()})
      .catch(leave).finally(()=>{check=null})
  }
  $('signout')?.addEventListener('click',event=>{
    if(event.ctrlKey || event.metaKey || event.shiftKey || event.altKey)return
    event.preventDefault()
    const target=event.currentTarget.href
    channel?.postMessage('logout')
    if(full)clearPlayer()
    window.top.location.href=target
  })
  if(full){
    if(channel)channel.onmessage=e=>{if(e.data==='logout')leave()}
    window.addEventListener('focus',revalidate)
    document.addEventListener('visibilitychange',revalidate)
    window.addEventListener('pagehide',()=>{queue=[];audio.reset();document.body.replaceChildren()})
    window.addEventListener('pageshow',event=>{if(event.persisted)location.reload()})
  }
}
