// Sites authenticates requests at its edge. Never trust these headers on a raw origin.
const digest = /^[0-9a-f]{64}$/
function configured(env){
  return !!(env.BUCKET && env.LISTENERS && digest.test(env.ROOM_LIBRARY || ''))
}

function access(request, env) {
  const id = request.headers.get('oai-authenticated-user-id')?.trim()
  const email = request.headers.get('oai-authenticated-user-email')?.trim().toLowerCase()
  const approved = (env.LISTENERS || '').toLowerCase().split(',').map(s => s.trim())
  // When enrolled, pin access to the Site-scoped ID as well as the email.
  const pinned=!env.LISTENER_ID || id===env.LISTENER_ID
  return id && email && approved.includes(email) && pinned && configured(env) ? 'member' : id ? 'visitor' : 'anonymous'
}

function response(body, type, status=200, head=false) {
  return new Response(head ? null : body, {status, headers:{
    'Content-Type': type, 'Cache-Control': 'private, no-store',
    'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
    'Cross-Origin-Resource-Policy': 'same-origin',
    'Content-Security-Policy': "base-uri 'self'; object-src 'none'; form-action 'self'"
  }})
}

function account(role, full) {
  if (role==='anonymous') return '<strong>Public collection</strong><a id="signin" target="_top" href="/signin-with-chatgpt?return_to=%2F">Sign in with ChatGPT</a><span id="accessNote">Private access is by invitation.</span>'
  const view = role!=='member' ? '<strong>Public collection</strong><span>Signed in without private access.</span>' : full
    ? '<strong>Full collection</strong><a href="/public">View public collection</a>'
    : '<strong>Public collection</strong><a href="/">Return to full collection</a>'
  return view + '<a id="signout" target="_top" href="/signout-with-chatgpt?return_to=%2F">Sign out</a>'
}

const missing = () => response('Not found','text/plain',404)
const unavailable = () => response('Collection temporarily unavailable. Please try again.', 'text/plain',503)
const documents = {
  '/members/catalog.js':['catalog.js','text/javascript; charset=utf-8'],
  '/members/discs.js':['discs.js','text/javascript; charset=utf-8'],
  '/members/disc-notes.md':['disc-notes.md','text/markdown; charset=utf-8']
}

// Older member snapshots may still list the withdrawn public recordings.
// Keep their stored bytes available to previously issued permanent links.
const retired = new Set(['sampler','sampler_3_turns'])

async function memberFile(env,name){
  const stored=await env.BUCKET.get('editions/'+env.ROOM_LIBRARY+'/'+name)
  if(!stored || !['catalog.js','discs.js'].includes(name))return stored
  // A public addition can ship without rewriting a private snapshot. Apply
  // the identical view to the member player and newly issued piece links.
  const raw=await stored.text()
  const missing=Object.entries(supplements).filter(([key,{anchor}])=>
    !raw.includes(JSON.stringify(key)) && raw.includes(JSON.stringify(anchor)))
  const remove=[...retired].filter(key=>raw.includes(JSON.stringify(key)))
  if(!missing.length && !remove.length)return new Response(raw)
  const source=edition['/'+name][1]
  if(name==='discs.js'){
    const prefix='const discs = '
    const data=JSON.parse(raw.slice(prefix.length))
    for(const key of remove)delete data.layouts[key]
    const {layouts}=JSON.parse(source.slice(prefix.length))
    for(const [key,{anchor}] of missing){
      if(data.layouts[anchor])data.layouts[key]=layouts[key]
    }
    return new Response(prefix+JSON.stringify(data))
  }
  const prefix='const pieces = ', divider='\nconst durations = '
  const unpack=text=>text.slice(prefix.length).split(divider).map(v=>JSON.parse(v))
  const [pieces,times]=unpack(raw)
  for(const key of remove)delete times[key]
  for(const piece of pieces){
    if(!piece.tracks.some(t=>retired.has(t.k)))continue
    piece.tracks=piece.tracks.filter(t=>!retired.has(t.k))
    piece.tag=piece.tracks[0]?.title
  }
  const [published,durations]=unpack(source)
  for(const [key,{anchor,standalone}] of missing){
    const item=published.find(p=>p.tracks[0]?.k===key)
    if(!item)continue
    if(standalone){
      // Follow the published order and keep all the existing favorites together.
      const index=pieces.findIndex(p=>p.group==='Favorites')
      pieces.splice(index<0 ? pieces.length : index,0,item)
    }else{
      const piece=pieces.find(p=>p.tracks[0]?.k===anchor)
      if(!piece)continue
      piece.tracks.unshift(item.tracks[0])
    }
    times[key]=durations[key]
  }
  return new Response(prefix+JSON.stringify(pieces.filter(p=>p.tracks.length))+divider+JSON.stringify(times))
}

async function audio(env,hash,head){
  if(!digest.test(hash)) return unavailable()
  const extra=Object.values(supplements).find(s=>s.digest===hash)
  if(extra)return response(head ? null : Uint8Array.from(atob(extra.audio),c=>c.charCodeAt(0)), 'audio/mpeg',200,head)
  const file=await env.BUCKET.get('mp3/'+hash)
  return file ? response(file.body,'audio/mpeg',200,head) : unavailable()
}

// Only fixed document names and entries in the runtime audio index can be read.
// Neither the revision nor the object key comes from a request parameter.
async function protectedRoute(env,path,head){
  if(Object.hasOwn(documents,path)){
    const [name,type]=documents[path]
    const object=await memberFile(env,name)
    return object ? response(object.body,type,200,head) : unavailable()
  }
  if(!/^\/audio\/[A-Za-z0-9_-]+\.mp3$/.test(path)) return missing()
  const index=await memberFile(env,'audio.json')
  if(!index) return unavailable()
  const hashes=await index.json()
  return Object.hasOwn(hashes,path) ? audio(env,hashes[path],head) : missing()
}

// Sharing is separate from library membership. Multiple listeners require an
// explicit sharing owner. No public request can select an edition or object key.
function canShare(request,env,member){
  const owner=(env.SHARE_OWNER || env.LISTENERS || '').trim().toLowerCase()
  return member && !!owner && request.headers.get('oai-authenticated-user-email')?.trim().toLowerCase()===owner
}

const sharePanel = `<details id="sharePiece">
  <summary>Share piece</summary>
  <p id="shareTitle"></p>
  <p>Anyone with this permanent link can play and forward all versions of this piece without signing in. Share only if you have permission for all included music and recordings.</p>
  <button id="getLink" type="button">Get permanent link</button>
  <div id="linkResult" hidden>
    <input id="pieceURL" aria-label="Permanent listening link" readonly>
    <button id="copyLink" type="button">Copy link</button>
  </div>
  <p role="status" id="linkStatus"></p>
</details>`

const noIndex = res => {
  res.headers.set('X-Robots-Tag','noindex, nofollow, noarchive')
  return res
}

function listeningPage(head){
  // Use the same player and styling without loading either library.
  const html=edition['/index.html'][1]
    .replace('<body>','<body data-collection="piece">')
    .replace('<script defer src="catalog.js"></script>','')
    .replace('<script defer src="discs.js"></script>','')
    .replace('src="player.js"','src="shared.js"')
    .replace('<!-- account -->','<span id="sharedStatus" role="status">Loading shared piece…</span>')
    .replace('Music credits and reuse terms','Public edition credits and reuse terms')
    .replace('Track manifest','Public track manifest')
  return noIndex(response(html,'text/html; charset=utf-8',200,head))
}

async function snapshot(env,first){
  const catalog=await (await memberFile(env,'catalog.js')).text()
  const [list,times]=catalog.split('\nconst durations = ')
  const piece=JSON.parse(list.slice('const pieces = '.length))
    .find(p=>p.group!=='Tests' && p.tracks[0]?.k===first)
  if(!piece)return null
  const allTimes=JSON.parse(times)
  const index=await (await memberFile(env,'audio.json')).json()
  const geometry=await (await memberFile(env,'discs.js')).text()
  const {turn,start,travel,diameter,center,tracks,names,nominal,drive,layouts}=
    JSON.parse(geometry.slice('const discs = '.length))
  const discs={turn,start,travel,diameter,center,tracks,names,nominal,drive,layouts:{}}
  const durations={}, hashes={}
  const include=key=>{
    if(!/^[A-Za-z0-9_-]+$/.test(key) || !(allTimes[key]>0))throw Error('Invalid clip')
    const path='/audio/'+key+'.mp3'
    const hash=index['/audio/original-'+key+'.mp3'] ?? index[path] ?? edition[path]?.[1]
    if(!digest.test(hash))throw Error('Missing clip')
    hashes[key]=hash
    durations[key]=allTimes[key]
    if(Object.hasOwn(layouts,key))discs.layouts[key]=layouts[key]
  }
  for(const track of piece.tracks){
    include(track.k)
    if(track.comparison)include(track.pianoKey || track.k+'p')
  }
  // Exclude auxiliary pages for other works. Preserve source credits.
  piece.links=[]
  return {view:{piece,discs,durations},hashes}
}

async function issueLink(env,first){
  // Reuse one random identifier per piece and edition, including concurrent clicks.
  const pointer='piece-ids/'+env.ROOM_LIBRARY+'/'+first
  const fresh={onlyIf:new Headers({'If-None-Match':'*'})}
  let token=await (await env.BUCKET.get(pointer))?.text()
  if(!token){
    const record=await snapshot(env,first)
    if(!record)return missing()
    const bytes=crypto.getRandomValues(new Uint8Array(32))
    token=Array.from(bytes,n=>n.toString(16).padStart(2,'0')).join('')
    if(!await env.BUCKET.put('pieces/'+token,JSON.stringify(record),fresh))return unavailable()
    if(!await env.BUCKET.put(pointer,token,fresh))token=await (await env.BUCKET.get(pointer)).text()
  }
  if(!digest.test(token))return unavailable()
  return response('/listen#'+token,'text/plain')
}

async function readLink(request,env,path,head){
  const token=request.headers.get('X-Piece-Link')
  if(!digest.test(token) || !configured(env))return missing()
  const clip=/^\/shared\/audio\/([A-Za-z0-9_-]+)\.mp3$/.exec(path)
  if(path!=='/shared/piece' && !clip)return missing()
  const record=await env.BUCKET.get('pieces/'+token)
  if(!record)return missing()
  const {view,hashes}=await record.json()
  if(!clip)return response(JSON.stringify(view),'application/json',200,head)
  if(!Object.hasOwn(hashes,clip[1]))return missing()
  return audio(env,hashes[clip[1]],head)
}

async function serve(request,env){
  const url=new URL(request.url), path=url.pathname
  const head=request.method==='HEAD'
  const role=access(request,env)
  const member=role==='member'
  if(request.method==='POST'){
    const issue=/^\/members\/share\/([A-Za-z0-9_-]+)$/.exec(path)
    if(!issue || !canShare(request,env,member) || request.headers.get('Origin')!==url.origin ||
       request.headers.get('X-Share-Piece')!=='1')return missing()
    return issueLink(env,issue[1])
  }
  if(!head && request.method!=='GET') return missing()
  if(path==='/listen')return listeningPage(head)
  if(path.startsWith('/shared/'))return noIndex(await readLink(request,env,path,head))
  if(path==='/' || path==='/index.html' || path==='/public'){
    const full=member && path!=='/public' && url.searchParams.get('edition')!=='public'
    let html=edition['/index.html'][1]
    if(full){
      const page=await memberFile(env,'index.html')
      if(!page) return unavailable()
      html=await page.text()
      if(canShare(request,env,member))html=html.replace('<div id="links"></div>', '<div id="links"></div>'+sharePanel)
    }
    const navigation=configured(env) ? account(role,full) : ''
    return response(html.replace('<!-- account -->',navigation),'text/html; charset=utf-8',200,head)
  }
  if(path==='/session') return response(role,'text/plain',200,head)
  if(!Object.hasOwn(edition,path)) return member ? protectedRoute(env,path,head) : missing()
  const [type,value]=edition[path]
  if(type==='audio/mpeg') return audio(env,value,head)
  return response(type==='application/pdf' ? Uint8Array.from(atob(value),c=>c.charCodeAt(0)) : value,type,200,head)
}

export default {
  async fetch(request,env){
    try {
      return await serve(request,env)
    } catch {
      return unavailable()
    }
  }
}
