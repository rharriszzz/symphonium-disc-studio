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
  'index.html':'<body><!-- account --><script src="members/catalog.js"></script></body>',
  'catalog.js':'synthetic catalogue', 'discs.js':'synthetic layout','disc-notes.md':'test notes',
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
test('no bucket passthrough, writable routes or private payload in the final build',async()=>{
  for(const path of ['/library/catalog.js','/members/audio.json','/members/index.html','/worker.js',
        '/.openai/hosting.json','/constructor','/audio/..%2fmembers/catalog.js','/editions/'+revision+'/catalog.js',
        '/mp3/'+Object.values(protectedAudio)[0]]){
    assert.equal((await request(path,owner)).status,404,path)
  }
  for(const path of ['/','/import','/members/catalog.js'])assert.equal((await request(path,owner,'POST')).status,404)
  const bundle=read('dist/server/index.js')
  for(const marker of [...Object.keys(protectedAudio),...Object.values(protectedAudio),revision,'BUCKET.put('])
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
    assert.equal(local.size,3)
    for(const path of local)urls.add(path)
  }
  assert.equal(urls.size,3)
  for(const path of urls){
    const r=await request(path)
    assert.equal(r.status,200)
    assert.equal(await r.text(),read('public'+path))
  }
})
