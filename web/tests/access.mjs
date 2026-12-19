import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {createHash} from 'node:crypto'
import {test} from 'node:test'
import worker from '../dist/server/index.js'

const read=p=>readFileSync(p,'utf8')
const hash=b=>createHash('sha256').update(b).digest('hex')
const clips=JSON.parse(read('public/catalog.js').split('const durations = ')[1])
const extra=Buffer.from('synthetic test clip')
const payload=process.argv[2] ? read(process.argv[2]) : JSON.stringify({
  'index.html':'<body><!-- account --><div id="links"></div><script src="members/catalog.js"></script></body>',
  'catalog.js':'const pieces = '+JSON.stringify([
    {title:'Sample',group:'Demo',tracks:[{k:'sample-only',comparison:true,pianoKey:'2p'},{k:'2'}]},
    {title:'Another',group:'Demo',tracks:[{k:'54'}]},
    {title:'Test',group:'Tests',tracks:[{k:'check'}]}
  ])+'\nconst durations = '+JSON.stringify({...clips,'sample-only':12}),
  'discs.js':'const discs = '+JSON.stringify({layouts:{'sample-only':{holes:[]},'54':{holes:[[1]]}}}),
  'disc-notes.md':'test notes',
  'audio.json':JSON.stringify({'/audio/sample-only.mp3':hash(extra)})
})
const revision=hash(payload)
const files=JSON.parse(payload)
const protectedAudio=JSON.parse(files['audio.json'])
const storage=new Map()
for(const [name,value] of Object.entries(files))storage.set('editions/'+revision+'/'+name,Buffer.from(value))
for(const key of Object.keys(clips)){
  const data=readFileSync('public/audio/'+key+'.mp3')
  storage.set('mp3/'+hash(data),data)
}
for(const [path,expected] of Object.entries(protectedAudio)){
  const data=process.argv[3]?readFileSync(process.argv[3]+path.replace('/audio/original-','/audio/')):extra
  assert.equal(hash(data),expected)
  storage.set('mp3/'+expected,data)
}
const owner={'oai-authenticated-user-id':'A','oai-authenticated-user-email':'TEST@example.org'}
const visitor={...owner,'oai-authenticated-user-email':'other@example.org'}
const env={ROOM_LIBRARY:revision,LISTENERS:'test@example.org',BUCKET:{async get(key){
  const body=storage.get(key)
  return body && {body,text:async()=>body.toString(),json:async()=>JSON.parse(body)}
}}}
const request=(url,headers={},method='GET',bindings=env)=>worker.fetch(new Request('https://localhost'+url,{method,headers}),bindings)
const paths=['/members/catalog.js','/members/discs.js','/members/disc-notes.md',...Object.keys(protectedAudio)]
test('only a configured member gets the combined view',async()=>{
  for(const headers of [{},visitor,owner]){
    const page=await (await request('/',headers)).text()
    assert.equal(page.includes('members/catalog.js'),headers===owner)
    assert.equal(page.includes('id="signin"'),headers!==visitor&&headers!==owner)
    assert.equal(page.includes('id="signout"'),headers===visitor||headers===owner)
    for(const preview of ['/?edition=public','/public'])
      assert.ok(!(await (await request(preview,headers)).text()).includes('members/catalog.js'))
  }
})
test('anonymous and unapproved requests never touch protected storage, even after sign-out',async()=>{
  assert.equal((await request('/members/catalog.js',owner,'GET',{...env,LISTENER_ID:'B'})).status,404)
  assert.equal((await request('/members/catalog.js',owner,'GET',{...env,LISTENER_ID:'A'})).status,200)
  let reads=0
  const guarded={...env,BUCKET:{get(){reads++;throw Error()}}}
  for(const path of paths){
    assert.equal((await request(path,owner)).status,200,path)
    for(const headers of [visitor,{}, {'oai-authenticated-user-email':'test@example.org'}, {'oai-authenticated-user-id':'A'}]){
      for(const method of ['GET','HEAD']){
        const res=await request(path+'?edition=full',headers,method,guarded)
        assert.equal(res.status,404,path)
        assert.match(res.headers.get('Cache-Control'),/no-store/)
      }
    }
  }
  assert.equal(reads,0)
})
test('a copy without runtime configuration cannot unlock the collection',async()=>{
  for(const bindings of [{},{...env,LISTENERS:''},{...env,ROOM_LIBRARY:''},{...env,BUCKET:null}]){
    const page=await (await request('/',owner,'GET',bindings)).text()
    assert.ok(!page.includes('members/catalog.js')&&!page.includes('id="signout"'))
    for(const path of paths)assert.equal((await request(path,owner,'GET',bindings)).status,404)
  }
  const noData={...env,BUCKET:{get:async()=>null}}
  for(const path of ['/',...paths])assert.equal((await request(path,owner,'GET',noData)).status,503)
  assert.equal((await request('/public',owner,'GET',noData)).status,200)
})
test('all public and private recordings and documents match the original bytes',async()=>{
  for(const key of Object.keys(clips)){
    const path='/audio/'+key+'.mp3'
    const r=await request(path)
    assert.equal(hash(Buffer.from(await r.arrayBuffer())),hash(readFileSync('public'+path)))
  }
  for(const [path,expected] of Object.entries(protectedAudio)){
    const r=await request(path,owner)
    assert.equal(hash(Buffer.from(await r.arrayBuffer())),expected)
    assert.match(r.headers.get('Cache-Control'),/no-store/)
  }
  for(const name of ['catalog.js','discs.js','disc-notes.md']){
    assert.equal(await (await request('/'+name)).text(),read('public/'+name))
    assert.equal(await (await request('/members/'+name,owner)).text(),files[name])
  }
})
test('no bucket passthrough, import routes or private payload in the final build',async()=>{
  for(const path of ['/library/catalog.js','/members/audio.json','/members/index.html','/worker.js',
        '/.openai/hosting.json','/constructor','/audio/..%2fmembers/catalog.js','/editions/'+revision+'/catalog.js',
        '/mp3/'+Object.values(protectedAudio)[0]]){
    assert.equal((await request(path,owner)).status,404,path)
  }
  for(const path of ['/','/import','/members/catalog.js'])assert.equal((await request(path,owner,'POST')).status,404)
  const bundle=read('dist/server/index.js')
  for(const marker of [...Object.keys(protectedAudio),...Object.values(protectedAudio),revision,'/audio-import','/import'])
    assert.ok(!bundle.includes(marker))
})
test('account navigation distinguishes the public and full collections',async()=>{
  for(const [headers,path,description,link] of [
    [{},'/', 'Public collection','/signin-with-chatgpt?return_to=%2F'],
    [visitor,'/', 'Signed in without private access.', '/signout-with-chatgpt?return_to=%2F'],
    [owner,'/', 'Full collection', '/public'],
    [owner,'/public', 'Return to full collection', '/']
  ]){
    const html=await (await request(path,headers)).text()
    assert.ok(html.includes(description) && html.includes('href="'+link+'"'))
    assert.equal(await (await request('/session',headers)).text(),
      headers===owner?'member':headers===visitor?'visitor':'anonymous')
  }
})
test('local source links and credits work without a repository login',async()=>{
  const urls=new Set()
  for(const file of ['catalog.js','rights.json','MUSIC.md']){
    const doc=await (await request('/'+file)).text()
    assert.doesNotMatch(doc,/github\.com\/rharriszzz\//)
    const local=new Set(doc.match(/\/sources\/[a-z_.-]+/g))
    assert.deepEqual(local,new Set(['/sources/minimal_example.json','/sources/tine-sequence.txt']))
    for(const path of local)urls.add(path)
  }
  for(const path of urls){
    const r=await request(path)
    assert.equal(r.status,200)
    assert.equal(await r.text(),read('public'+path))
  }
})

const music=JSON.parse(files['catalog.js'].slice('const pieces = '.length).split('\nconst durations = ')[0])
const songs=music.filter(p=>p.group!=='Tests')
const layouts=JSON.parse(files['discs.js'].slice('const discs = '.length)).layouts
const publishing={...owner,Origin:'https://localhost','X-Share-Piece':'1'}
const endpoint=p=>'/members/share/'+p.tracks[0].k
const makeStore=()=>({
  ...env,BUCKET:{
    get:env.BUCKET.get,
    async put(key,data,options){
      assert.match(key,/^pieces\/[0-9a-f]{64}$|^piece-ids\/[0-9a-f]{64}\/[A-Za-z0-9_-]+$/)
      assert.equal(options.onlyIf.get('If-None-Match'),'*')
      if(storage.has(key))return null
      storage.set(key,Buffer.from(data))
      return {}
    }
  }
})
async function share(piece){
  const r=await request(endpoint(piece),publishing,'POST',makeStore())
  assert.equal(r.status,200)
  assert.match(r.headers.get('Cache-Control'),/no-store/)
  const path=await r.text()
  assert.match(path,/^\/listen#[a-f0-9]{64}$/)
  return {'X-Piece-Link':path.split('#')[1]}
}
test('only the sharing owner can issue a link for a known musical title',async()=>{
  const url=endpoint(songs[0])
  const multiple={...makeStore(),LISTENERS:'test@example.org,other@example.org',SHARE_OWNER:'test@example.org'}
  const before=storage.size
  for(const headers of [{},visitor,owner,{...publishing,Origin:'https://other.example'},
    {...publishing,...visitor},{...publishing,'X-Share-Piece':''}]){
    assert.equal((await request(url,headers,'POST',multiple)).status,404)
  }
  assert.equal((await request(url,publishing,'POST',{...multiple,SHARE_OWNER:''})).status,404)
  assert.equal((await request(url,publishing)).status,404)
  for(const path of [endpoint(music.find(p=>p.group==='Tests')),'/members/share/unknown','/import','/audio-import']){
    assert.equal((await request(path,publishing,'POST',multiple)).status,404)
  }
  assert.equal(storage.size,before)
  for(const headers of [owner,visitor,{}]){
    const html=await (await request('/',headers,'GET',multiple)).text()
    assert.equal(html.includes('id="sharePiece"'),headers===owner)
  }
})
test('a forwarded link is independent of login, the ordinary music library and future editions',async()=>{
  const page=await request('/listen',owner)
  assert.match(page.headers.get('X-Robots-Tag'),/noindex/)
  const html=await page.text()
  assert.match(html,/src="shared.js"/)
  assert.doesNotMatch(html,/catalog\.js|discs\.js|members\/|id="sharePiece"|id="signin"/)
  const [link,same]=await Promise.all([share(songs[0]),share(songs[0])])
  assert.deepEqual(link,same)
  for(const l of [{},{'X-Piece-Link':'abc'},{'X-Piece-Link':'0'.repeat(64)}]){
    for(const method of ['GET','HEAD'])assert.equal((await request('/shared/piece',l,method)).status,404)
  }
  for(const path of paths)assert.equal((await request(path,link)).status,404)
  assert.equal(await (await request('/session',link)).text(),'anonymous')
  assert.equal((await request(endpoint(songs[1]),link,'POST')).status,404)
  for(const account of [owner,visitor,{}]){
    const r=await request('/shared/piece?track=other',{...account,...link},'GET',{...env,ROOM_LIBRARY:'b'.repeat(64)})
    assert.equal((await r.json()).piece.title,songs[0].title)
  }
})
test('each piece exposes exactly its own arrangements, comparisons, layouts and audio',async()=>{
  const tokens=new Set()
  for(const p of songs){
    const link=await share(p)
    const token=link['X-Piece-Link']
    assert.ok(!tokens.has(token))
    tokens.add(token)
    const r=await request('/shared/piece',link)
    assert.match(r.headers.get('Cache-Control'),/no-store/)
    const data=await r.json()
    assert.deepEqual(Object.keys(data).sort(),['discs','durations','piece'])
    assert.deepEqual(data.piece,{...p,links:[]})
    const keys=new Set()
    for(const t of p.tracks){
      keys.add(t.k)
      if(t.comparison)keys.add(t.pianoKey||t.k+'p')
    }
    assert.deepEqual(new Set(Object.keys(data.durations)),keys)
    assert.deepEqual(data.discs.layouts,Object.fromEntries(Object.entries(layouts).filter(([k])=>keys.has(k))))
    for(const key of keys){
      const normal='/audio/'+key+'.mp3'
      const original='/audio/original-'+key+'.mp3'
      const expected=protectedAudio[original]||protectedAudio[normal]||hash(readFileSync('public'+normal))
      const a=await request('/shared'+normal,link)
      assert.equal(a.status,200)
      assert.equal(hash(Buffer.from(await a.arrayBuffer())),expected)
      assert.match(a.headers.get('Cache-Control'),/no-store/)
    }
    for(const other of songs){
      const key=other.tracks[0].k
      if(!keys.has(key))assert.equal((await request('/shared/audio/'+key+'.mp3',link,'HEAD')).status,404)
    }
    for(const path of ['/shared/audio/constructor.mp3','/shared/catalog.js','/shared/discs.js','/shared/audio.json'])
      assert.equal((await request(path,link)).status,404)
  }
})

test('a prior member edition gets the sparse prelude even without a new storage upload',async()=>{
  const key='prelude17-clear', previous='rhythm-prelude17'
  const path='/audio/'+key+'.mp3', bytes=readFileSync('public'+path)
  const data=JSON.parse(read('public/discs.js').slice('const discs = '.length))
  const layout=data.layouts[key]
  assert.equal(layout.holes.length,104)
  assert.equal(layout.collisions.length,0)
  delete data.layouts[key]
  const list=JSON.parse(read('public/catalog.js').slice('const pieces = '.length).split('\nconst durations = ')[0])
  const prelude=list.find(p=>p.tracks[0].k===key)
  assert.equal(prelude.tracks[0].pianoKey,'21p')
  const old=structuredClone(prelude)
  old.tracks.shift()
  assert.equal(old.tracks[0].k,previous)
  const times={...clips}
  delete times[key]
  const version='c'.repeat(64)
  const store=makeStore()
  const prior={...store,ROOM_LIBRARY:version}
  const base='editions/'+version+'/'
  storage.set(base+'catalog.js',Buffer.from('const pieces = '+JSON.stringify([old])+'\nconst durations = '+JSON.stringify(times)))
  storage.set(base+'discs.js',Buffer.from('const discs = '+JSON.stringify(data)))
  storage.set(base+'audio.json',Buffer.from('{}'))
  prior.BUCKET.get=k=>k==='mp3/'+hash(bytes) ? null : env.BUCKET.get(k)
  for(const auth of [{},owner]){
    const r=await request(path,auth,'GET',prior)
    assert.equal(hash(Buffer.from(await r.arrayBuffer())),hash(bytes))
  }
  const updated=await (await request('/members/catalog.js',owner,'GET',prior)).text()
  const [songs,clock]=updated.slice('const pieces = '.length).split('\nconst durations = ').map(v=>JSON.parse(v))
  assert.deepEqual(songs,[prelude])
  assert.equal(clock[key],clips[key])
  const geometry=await (await request('/members/discs.js',owner,'GET',prior)).text()
  assert.deepEqual(JSON.parse(geometry.slice('const discs = '.length)).layouts[key],layout)
  const result=await request(endpoint(prelude),publishing,'POST',prior)
  assert.equal(result.status,200)
  const link={'X-Piece-Link':(await result.text()).split('#')[1]}
  const shared=await (await request('/shared/piece',link,'GET',prior)).json()
  assert.deepEqual(shared.piece.tracks,prelude.tracks)
  assert.deepEqual(shared.discs.layouts[key],layout)
  const audio=await request('/shared'+path,link,'GET',prior)
  assert.equal(hash(Buffer.from(await audio.arrayBuffer())),hash(bytes))
})

test('older member catalogs retain only the other arrangement when the sampler is retired',async()=>{
  const prior={...makeStore(),ROOM_LIBRARY:'d'.repeat(64)}
  const base='editions/'+prior.ROOM_LIBRARY+'/'
  const track={k:'54',title:'Existing arrangement'}
  const withdrawn=[{k:'sampler'},{k:'sampler_3_turns'}]
  const item={group:'Demo',tag:'Several versions',tracks:[track,...withdrawn]}
  const old=[item,{group:'Demo',tracks:withdrawn}]
  const times={'54':clips['54'],sampler:28,sampler_3_turns:84}
  const layouts={'54':{holes:[]},sampler:{},sampler_3_turns:{}}
  storage.set(base+'catalog.js',Buffer.from('const pieces = '+JSON.stringify(old)+'\nconst durations = '+JSON.stringify(times)))
  storage.set(base+'discs.js',Buffer.from('const discs = '+JSON.stringify({layouts})))
  storage.set(base+'audio.json',Buffer.from('{}'))
  const fetchText=async path=>(await request(path,owner,'GET',prior)).text()
  const catalog=await fetchText('/members/catalog.js')
  const [pieces,clock]=catalog.slice('const pieces = '.length).split('\nconst durations = ').map(v=>JSON.parse(v))
  assert.deepEqual(pieces,[{...item,tag:track.title,tracks:[track]}])
  assert.deepEqual(clock,{'54':clips['54']})
  const discs=await fetchText('/members/discs.js')
  assert.deepEqual(JSON.parse(discs.slice('const discs = '.length)).layouts,{'54':layouts['54']})
  for(const auth of [{},owner]){
    for(const path of ['/audio/sampler.mp3','/audio/sampler_3_turns.mp3','/sources/pachelbel_sampler.json'])
      assert.equal((await request(path,auth,'GET',prior)).status,404)
  }
  const result=await request(endpoint(item),publishing,'POST',prior)
  assert.equal(result.status,200)
  const link={'X-Piece-Link':(await result.text()).split('#')[1]}
  const shared=await (await request('/shared/piece',link,'GET',prior)).json()
  assert.deepEqual(shared.piece.tracks,[track])
})

test('the five new titles play and share from a pre-release member snapshot',async()=>{
  const expected=['bach-musette','bach-gavotte','grieg-watchman','bach-bourree','grieg-bells']
  const docs=read('public/catalog.js').slice('const pieces = '.length).split('\nconst durations = ')
  const [pieces,times]=docs.map(v=>JSON.parse(v))
  const added=pieces.filter(p=>p.group==='Bach & Grieg')
  assert.deepEqual(added.map(p=>p.tracks[0].k),expected)
  const before=pieces.filter(p=>p.group!=='Bach & Grieg')
  const data=JSON.parse(read('public/discs.js').slice('const discs = '.length))
  const old=structuredClone(data)
  const missing=new Set()
  for(const key of expected){
    delete times[key]
    delete old.layouts[key]
    missing.add('mp3/'+hash(readFileSync('public/audio/'+key+'.mp3')))
  }
  const prior={...makeStore(),ROOM_LIBRARY:'e'.repeat(64)}
  const base='editions/'+prior.ROOM_LIBRARY+'/'
  storage.set(base+'catalog.js',Buffer.from('const pieces = '+JSON.stringify(before)+'\nconst durations = '+JSON.stringify(times)))
  storage.set(base+'discs.js',Buffer.from('const discs = '+JSON.stringify(old)))
  storage.set(base+'audio.json',Buffer.from('{}'))
  prior.BUCKET.get=k=>missing.has(k)?null:env.BUCKET.get(k)
  const catalog=await (await request('/members/catalog.js',owner,'GET',prior)).text()
  const [songs,clock]=catalog.slice('const pieces = '.length).split('\nconst durations = ').map(v=>JSON.parse(v))
  assert.deepEqual(songs,pieces)
  assert.deepEqual(clock,clips)
  const geometry=await (await request('/members/discs.js',owner,'GET',prior)).text()
  assert.deepEqual(JSON.parse(geometry.slice('const discs = '.length)),data)
  for(const p of added){
    const key=p.tracks[0].k, path='/audio/'+key+'.mp3'
    const result=await request(endpoint(p),publishing,'POST',prior)
    assert.equal(result.status,200)
    const link={'X-Piece-Link':(await result.text()).split('#')[1]}
    const shared=await (await request('/shared/piece',link,'GET',prior)).json()
    assert.deepEqual(shared.piece,p)
    assert.deepEqual(shared.discs.layouts,{[key]:data.layouts[key]})
    for(const [prefix,auth] of [['',{}],['',owner],['/shared',link]]){
      const res=await request(prefix+path,auth,'GET',prior)
      assert.equal(res.status,200)
      assert.equal(hash(Buffer.from(await res.arrayBuffer())),hash(readFileSync('public'+path)))
    }
  }
})
