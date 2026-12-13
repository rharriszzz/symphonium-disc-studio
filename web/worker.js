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

async function memberFile(env,name){
  return env.BUCKET.get('editions/'+env.ROOM_LIBRARY+'/'+name)
}

async function audio(env,hash,head){
  if(!digest.test(hash)) return unavailable()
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

async function serve(request,env){
  const url=new URL(request.url), path=url.pathname
  const head=request.method==='HEAD'
  if(!head && request.method!=='GET') return missing()
  const role=access(request,env)
  const member=role==='member'
  if(path==='/' || path==='/index.html' || path==='/public'){
    const full=member && path!=='/public' && url.searchParams.get('edition')!=='public'
    let html=edition['/index.html'][1]
    if(full){
      const page=await memberFile(env,'index.html')
      if(!page) return unavailable()
      html=await page.text()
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
