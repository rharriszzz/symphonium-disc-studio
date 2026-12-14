// Run with node tests/playback.test.cjs. Uses the real player UI handlers
// with a deterministic clock, fake Web Audio and a minimal DOM. No audio files.
const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const root = path.resolve(__dirname, '..')
const web = fs.existsSync(path.join(root, 'public/player.js'))
const read = name => fs.readFileSync(path.join(root, web ? 'public' : 'listening', name), 'utf8')

function fixture(plans = [], query = '') {
  let ms = 0, activated = false, loads = 0, failLoads = 0
  const contexts = [], nodes = [], timers = new Map(), elements = new Map()
  function timer(fn, delay, repeat = false) {
    const key = Symbol()
    timers.set(key, {fn, at:ms+delay, interval:repeat ? delay : 0})
    return key
  }
  async function advance(delta) {
    const end = ms + delta
    while (true) {
      await new Promise(resolve => setImmediate(resolve))
      const next = [...timers].filter(([,t]) => t.at <= end).sort((a,b) => a[1].at-b[1].at)[0]
      if (!next) break
      const [key,t] = next
      ms = t.at
      if (t.interval) t.at += t.interval
      else timers.delete(key)
      t.fn()
    }
    ms = end
  }
  class Context {
    constructor(...args) {
      assert.equal(args.length, 0)
      this.plan = plans.shift() || {}
      this.state = 'suspended'
      this.sampleRate = 44100
      this.from = ms
      this.gesture = activated
      this.decodes = 0
      contexts.push(this)
    }
    get currentTime() { return this.frozen ?? (ms-this.from)/1000 }
    resume() {
      this.resumeGesture = activated
      if (this.plan.hang) return new Promise(()=>{})
      if (this.plan.blocked) return Promise.reject(Object.assign(Error('Tap required'),{name:'NotAllowedError'}))
      this.state = 'running'
      if (this.plan.freeze) this.frozen = 0
      return Promise.resolve()
    }
    close() { this.state = 'closed'; return Promise.resolve() }
    decodeAudioData() {
      ++this.decodes
      if (this.plan.decode) return this.plan.decode(this.decodes)
      return Promise.resolve({duration:30})
    }
    createBufferSource() {
      const node = {
        connect(){}, disconnect(){this.detached=true},
        start(when,offset){this.when=when;this.offset=offset},
        stop(t){this.until=t;this.stopped=true}
      }
      nodes.push(node)
      return node
    }
  }
  class Element extends EventTarget {
    constructor() {
      super()
      this.children=[];this.value='';this.textContent='';this.dataset={}
      this.classList={toggle(){}}
    }
    append(...children){this.children.push(...children)}
    replaceChildren(...children){this.children=children}
    setAttribute(){} remove(){} scrollIntoView(){} add(){}
    click(){if(!this.disabled)this.onclick?.()}
  }
  const el = id => {
    if (!elements.has(id)) elements.set(id, new Element())
    return elements.get(id)
  }
  const document = Object.assign(new Element(),{
    hidden:false, visibilityState:'visible',getElementById:el,
    createElement:()=>new Element(), querySelectorAll:()=>[],
    head:{append(script){
      ++loads
      if(failLoads){--failLoads;script.onerror();return}
      const key=script.src.split('/')[1].split('.')[0]
      run('clips['+JSON.stringify(key)+']="YQ=="')
      script.onload()
    }}
  })
  const window = new Element()
  window.getSelection=()=>null
  const track=k=>({k,title:k,body:'',comparison:true,spec:'',kind:'Music box'})
  const pieces=['delayed','second','third'].map(k=>({
    title:k,by:'test',tag:'',group:'Favorites',tracks:[track(k)],links:[]
  }))
  pieces[0].title='First demo' // initial title in the hosted player
  pieces[0].tracks.push(track('short'))
  pieces[0].tracks[0].startDelay=.3
  pieces[0].tracks[0].rhythm=true
  pieces[0].tracks[0].earlier='short'
  const env=vm.createContext({
    window, document, navigator:{userAgent:'iPhone'}, performance:{now:()=>ms},
    atob, URL, URLSearchParams, AbortController, AudioContext:Context,
    setTimeout:timer,setInterval:(fn,n)=>timer(fn,n,true),clearTimeout:k=>timers.delete(k),
    cancelAnimationFrame(){},requestAnimationFrame(){},innerWidth:1024,
    matchMedia:()=>({matches:false}),Option:Element,location:new URL('https://example.org/'+query),
    history:{replaceState(){}},createDiscView:()=>({select(){},rotate(){}}),
    discs:{layouts:{}},pieces,durations:{'delayed':28,'delayedp':28,short:24,second:28,third:28},
    async fetch(){++loads;if(failLoads){--failLoads;throw Error('Offline')}return {ok:true,arrayBuffer:async()=>new ArrayBuffer(1)}}
  })
  function run(code){return vm.runInContext(code,env)}
  run(read('playback.js'))
  if(web)run(read('player.js'))
  else for(const m of read('index.html').matchAll(/<script>([\s\S]*?)<\/script>/g))run(m[1])
  function tap(id){
    activated=true
    try{(typeof id==='string'?el(id):id).click()}finally{activated=false}
  }
  function visible(show){
    document.hidden=!show
    document.visibilityState=show?'visible':'hidden'
    document.dispatchEvent(new Event('visibilitychange'))
  }
  return {run,advance,tap,el,contexts,nodes,visible,window,
    get loads(){return loads},failNextLoad(){failLoads++}}
}

test('lock with a running clock, unlock and one Play tap restore position and activation',async()=>{
  const f=fixture()
  f.tap('play')
  assert.equal(f.run('audio.playing'),false)
  await f.advance(3400)
  const at=f.run('now()')
  assert.ok(at>3)
  f.visible(false)
  await f.advance(60000)
  f.visible(true)
  assert.equal(f.el('play').textContent,'Play')
  assert.equal(f.contexts.length,1)
  assert.equal(f.contexts[0].state,'closed')
  assert.equal(f.run('now()'),at)
  f.tap('play')
  assert.ok(f.contexts[1].gesture && f.contexts[1].resumeGesture)
  await f.advance(50)
  assert.equal(f.nodes[1].offset,at)
  assert.equal(f.el('play').textContent,'Pause')
  assert.match(f.run('audio.report(id())'),/44100 Hz[\s\S]+Advancing[\s\S]+Page hidden/)
})

for(const state of ['interrupted','closed','suspended']){
  test(state+' statechange invalidates context and ignores obsolete callbacks',async()=>{
    const f=fixture()
    f.tap('play');await f.advance(900)
    const old=f.contexts[0],late=old.onstatechange
    old.state=state;late()
    f.tap('play');await f.advance(50);late()
    assert.equal(f.contexts.length,2)
    assert.equal(f.run('audio.playing'),true)
    assert.ok(f.nodes[0].detached)
  })
}

test('persisted pageshow and pagehide preserve a paused position',async()=>{
  const f=fixture()
  f.tap('play');await f.advance(2100);f.tap('play')
  const t=f.run('now()')
  f.window.dispatchEvent(new Event('pagehide'))
  f.window.dispatchEvent(Object.assign(new Event('pageshow'),{persisted:true}))
  f.tap('play');await f.advance(55)
  assert.equal(f.nodes.at(-1).offset,t)
  assert.equal(f.contexts.length,2)
})

test('rejected decode is evicted and retry loads fresh bytes',async()=>{
  const f=fixture([{decode:n=>n===1?Promise.reject(Error('Bad data')):Promise.resolve({duration:30})}])
  f.tap('play');await f.advance(100)
  assert.match(f.el('status').textContent,/decode/)
  assert.equal(f.run('audio.active'),false)
  f.tap('play');await f.advance(100)
  assert.equal(f.loads,2)
  assert.equal(f.nodes.length,1)
  assert.match(f.run('audio.report(id())'),/Bad data/)
})

test('load error followed by Play retries the same clip',async()=>{
  const f=fixture()
  f.failNextLoad();f.tap('play');await f.advance(100)
  assert.match(f.el('status').textContent,/load/)
  f.tap('play');await f.advance(100)
  assert.equal(f.loads,2)
  assert.equal(f.nodes.length,1)
})

for (const plan of [{freeze:true},{hang:true}]) {
  test((plan.freeze?'running with frozen clock':'resume never resolves')+' triggers bounded replacement', async()=>{
    const f=fixture([plan])
    f.tap('play');await f.advance(500)
    assert.equal(f.nodes.length,0)
    assert.equal(f.run('audio.playing'),false)
    await f.advance(1300)
    assert.equal(f.contexts.length,2)
    assert.equal(f.nodes.length,1)
    assert.equal(f.run('audio.playing'),true)
  })
}

test('persistent failure stops retrying, next user gesture starts a fresh session',async()=>{
  const f=fixture([{hang:true},{blocked:true}])
  f.tap('play');await f.advance(6000)
  assert.equal(f.contexts.length,2)
  assert.match(f.el('status').textContent,/Tap Play/)
  f.tap('play');await f.advance(60)
  assert.ok(f.contexts[2].resumeGesture)
  assert.equal(f.nodes.length,1)
})

test('clock stalls in mid-track despite running state',async()=>{
  const f=fixture()
  f.tap('play');await f.advance(3100)
  f.contexts[0].frozen=f.contexts[0].currentTime
  const t=f.run('now()')
  await f.advance(2100)
  assert.equal(f.el('play').textContent,'Play')
  assert.match(f.run('audio.report(id())'),/clock stopped/)
  f.tap('play');await f.advance(100)
  assert.equal(f.nodes.at(-1).offset,t)
})

test('rapid Play taps do not overlap or skip, switching cancels late decodes',async()=>{
  let release
  const f=fixture([{decode:n=>n===1?new Promise(r=>release=r):Promise.resolve({duration:30})}])
  for(let i=0;i<6;i++)f.tap('play')
  await f.advance(100)
  assert.equal(f.loads,1)
  f.run('select(1,0)');await f.advance(100)
  release({duration:30});await f.advance(100)
  assert.equal(f.run('id()'),'second')
  assert.equal(f.nodes.length,1)
  assert.equal(f.nodes[0].offset,0)
  assert.equal(f.nodes[0].when,.1+.025)
})

test('lock during pending decode prevents a late start; playlist resumes and advances once',async()=>{
  let release
  const f=fixture([{decode:()=>new Promise(r=>release=r)}])
  f.tap('queue');await f.advance(60)
  f.visible(false);f.visible(true)
  f.tap('play');await f.advance(100)
  release({duration:30});await f.advance(100)
  assert.equal(f.nodes.length,1)
  const end=f.nodes[0].onended
  end();end();await f.advance(100)
  assert.equal(f.run('id()'),'second')
  assert.equal(f.nodes.length,2)
  f.nodes[1].onended();await f.advance(100)
  assert.equal(f.run('id()'),'third')
  f.nodes[2].onended()
  assert.equal(f.run('queue.length'),0)
  assert.equal(f.run('audio.active'),false)
})

test('seek, comparison, repeat, startup margin and eight-second join',async()=>{
  const f=fixture()
  f.tap('play');await f.advance(1000)
  assert.equal(f.nodes[0].when,.35)
  assert.equal(f.nodes[0].loopEnd,28)
  if(web)f.tap('repeat')
  else {f.el('repeat').checked=true;f.el('repeat').onchange()}
  assert.ok(f.nodes[0].loop)
  f.el('seek').value='8.75'
  f.el('seek').onchange({target:f.el('seek')});await f.advance(100)
  assert.equal(f.nodes.at(-1).offset,8.75)
  const t=f.run('now()')
  f.tap('compare');await f.advance(100)
  assert.equal(f.nodes.at(-1).offset,t)
  assert.equal(f.run('id()'),'delayedp')
  f.tap('join');await f.advance(100)
  const last=f.nodes.at(-1)
  assert.equal(last.offset,24)
  assert.ok(last.loop)
  assert.equal(last.until-last.when,8)
})

test('a hung decode times out and Play retries, even if the old decoder finishes later',async()=>{
  let release
  const f=fixture([{decode:n=>n===1?new Promise(r=>release=r):Promise.resolve({duration:30})}])
  f.tap('play');await f.advance(10100)
  assert.equal(f.el('play').disabled,false)
  assert.match(f.run('audio.report(id())'),/decode timed out/)
  f.tap('play');await f.advance(90)
  release({duration:4});await f.advance(100)
  assert.equal(f.nodes.length,1)
  assert.equal(f.nodes[0].loopEnd,28)
})

test('unlock halfway through Hear the join keeps only the remaining preview',async()=>{
  const f=fixture()
  f.tap('join');await f.advance(5050)
  f.visible(false);f.visible(true)
  f.tap('play');await f.advance(100)
  const node=f.nodes.at(-1)
  assert.equal(node.offset,1)
  assert.ok(Math.abs(node.until-node.when-3)<1e-6)
  node.onended()
  assert.equal(f.run('audio.active'),false)
})

test('a failed playlist item can be retried without skipping or losing the queue',async()=>{
  const f=fixture()
  f.tap('queue');await f.advance(100)
  f.failNextLoad();f.nodes[0].onended();await f.advance(100)
  assert.equal(f.run('id()'),'second')
  assert.equal(f.run('queue.length'),3)
  f.tap('play');await f.advance(100);f.nodes.at(-1).onended();await f.advance(100)
  assert.equal(f.run('id()'),'third')
})

test('Reset audio and play replaces even an advancing context on a user gesture',async()=>{
  const f=fixture()
  f.tap('play');await f.advance(1050)
  const t=f.run('now()')
  const button=f.el('audioDiagnostics').children.find(e=>e.textContent==='Reset audio and play')
  f.tap(button);await f.advance(100)
  assert.ok(f.contexts[1].resumeGesture)
  assert.equal(f.contexts.length,2)
  assert.equal(f.contexts[0].state,'closed')
  assert.equal(f.nodes[1].offset,t)
})

if(web)test('sign-in keeps bookmarks but never forwards an arbitrary destination',()=>{
  const destination=f=>new URL(f.el('signin').href,'https://example.org/').searchParams.get('return_to')
  assert.equal(destination(fixture()),'/')
  assert.equal(destination(fixture([],'?track=second&piano=1&edition=public')),'/?track=second&piano=1')
  assert.equal(destination(fixture([],'?collection=factory')),'/?collection=factory')
  assert.equal(destination(fixture([],'?track=//example.net&return_to=//example.net')),'/')
  const f=fixture([],'?track=members-only&piano=1')
  assert.equal(destination(f),'/?track=members-only&piano=1')
  assert.match(f.el('accessNote').textContent,/outside/)
  f.run('select(1,0)')
  assert.equal(destination(f),'/?track=second')
  assert.doesNotMatch(f.el('accessNote').textContent,/outside/)
})

const diagnostics = f => f.run('audio.report(id())')
const diagnosticButton = (f,label) => f.el('audioDiagnostics').children.find(e=>e.textContent===label)

test('counter deltas distinguish startup, later changes, idle time and cached replay',async()=>{
  const f=fixture()
  f.tap('play')
  const c=f.contexts[0]
  const stats=c.playbackStats={underrunEvents:1,underrunDuration:.009}
  c.baseLatency=.004
  c.outputLatency=.012
  await f.advance(800)
  stats.underrunEvents++
  stats.underrunDuration+=.007
  await f.advance(3000)
  stats.underrunEvents++
  stats.underrunDuration+=.010
  await f.advance(400)
  f.tap('play')
  stats.underrunEvents++
  stats.underrunDuration+=.002
  f.tap('play')
  await f.advance(100)
  const report=diagnostics(f)
  assert.match(report,/Session underruns .*: 4 \/ 28.0 ms/)
  assert.match(report,/at start: 1 \/ 9.0 ms · added: 2 \/ 17.0 ms/)
  assert.match(report,/First 2\.\d+ s: 1 \/ 7.0 ms · later: 1 \/ 10.0 ms/)
  assert.match(report,/Last counter increase observed/)
  assert.match(report,/Latency .*: 4.0 ms \/ 12.0 ms/)
  assert.match(report,/Cached .*\nUnderruns .*at start: 4 \/ 28.0 ms · added: 0 \/ 0.0 ms/)
  assert.equal(f.contexts.length,1)
  assert.equal(f.nodes.length,2)
})

test('skip report freezes before reset, survives queue changes and copies without URLs',async()=>{
  const f=fixture()
  const mark=diagnosticButton(f,'I heard a skip')
  f.tap(mark)
  assert.doesNotMatch(diagnostics(f),/Listener marked/)
  f.tap('play')
  f.contexts[0].playoutStats={underrunEvents:0,underrunDuration:0}
  await f.advance(900)
  f.tap(mark)
  const snapshot=diagnostics(f).split('Listener marked')[1].split('Recent plays')[0]
  assert.match(snapshot,/clip position .*#1 · delayed · session 1 · playing/s)
  assert.equal(f.nodes.length,1)
  f.contexts[0].playoutStats.underrunEvents=9
  f.tap(diagnosticButton(f,'Reset audio and play'))
  await f.advance(100)
  f.tap('queue');await f.advance(100)
  f.nodes.at(-1).onended();await f.advance(100)
  f.run("navigator.clipboard={writeText:async text=>window.copied=text}")
  f.tap(diagnosticButton(f,'Copy report'))
  const copy=f.window.copied
  assert.ok(copy.includes(snapshot))
  assert.match(copy,/#4 · second · session 2/)
  assert.doesNotMatch(copy,/https?:\/\//)
})

test('unsupported or blocked device counters never prevent playback or pretend zero',async()=>{
  const f=fixture()
  f.tap('play')
  for(const key of ['playbackStats','playoutStats','outputLatency','baseLatency'])
    Object.defineProperty(f.contexts[0],key,{get(){throw Error('unavailable')}})
  await f.advance(3100)
  assert.match(diagnostics(f),/added: unavailable \/ unavailable/)
  assert.match(diagnostics(f),/Latency .*: unavailable \/ unavailable/)
  assert.ok(f.run('audio.playing'))
  f.nodes[0].onended()
  f.tap(diagnosticButton(f,'I heard a skip'))
  assert.match(diagnostics(f),/after playback\n#1 · delayed · session 1 · ended/)
})

test('an animation gap and an audio clock jump are independent observations',async()=>{
  const f=fixture()
  f.run('requestAnimationFrame = fn => { if(fn.name==="frame") window.observe=fn }')
  f.tap('play');await f.advance(200)
  f.window.observe()
  await f.advance(220)
  assert.match(diagnostics(f),/frame gaps >50 ms: 1 · longest: 150 ms · last at \+0.15 s\nClock differences >50 ms: 0/)
  f.contexts[0].from-=120
  await f.advance(400)
  assert.match(diagnostics(f),/Clock differences >50 ms: 1 · largest: 120 ms/)
  assert.equal(f.nodes.length,1)
  f.visible(false);await f.advance(8000);f.visible(true)
  assert.match(diagnostics(f),/longest: 150 ms/)
})

test('retry and source counts are separate and only five recent starts are kept',async()=>{
  const f=fixture([{freeze:true}])
  f.tap('play');await f.advance(1200)
  assert.match(diagnostics(f),/session 2 · playing after retry/)
  for(let i=0;i<6;i++){
    f.run('audio.play({key:id(),offset:1,duration:28})')
    await f.advance(100)
  }
  const report=diagnostics(f)
  assert.match(report,/Source starts: 7 · automatic retries: 1/)
  assert.doesNotMatch(report,/#1 |#2 /)
  assert.equal(report.match(/#\d+ ·/g).length,5)
})

test('new output warms on audio time before any notes, cached replay needs only its usual clock check',async()=>{
  const f=fixture()
  f.tap('join')
  assert.ok(f.contexts[0].resumeGesture)
  f.contexts[0].frozen=.012
  await f.advance(120)
  assert.equal(f.nodes.length,0)
  f.contexts[0].frozen=.051
  await f.advance(10)
  assert.equal(f.nodes[0].offset,24)
  assert.equal(f.nodes[0].when,.051)
  assert.equal(f.nodes[0].until-f.nodes[0].when,8)
  delete f.contexts[0].frozen
  f.tap('join');await f.advance(25)
  assert.equal(f.nodes.length,2)
  assert.equal(f.contexts.length,1)
  assert.equal(f.loads,1)
})

test('an early Play waits for first paint, but a missing paint report cannot hold up audio indefinitely',async()=>{
  for(const paints of [true,false]){
    const f=fixture()
    f.run('globalThis.PerformancePaintTiming=class {};performance.getEntriesByType=()=>[]')
    f.tap('play')
    await f.advance(150)
    assert.equal(f.nodes.length,0)
    if(paints)f.run('performance.getEntriesByType=()=>[{}]')
    await f.advance(paints?25:250)
    assert.equal(f.nodes.length,1)
    assert.ok(f.contexts[0].resumeGesture)
    assert.ok(Math.abs(f.nodes[0].when-(paints ? .475 : .675))<1e-6)
  }
})

test('interruption during startup cancels old source even when first paint arrives later',async()=>{
  const f=fixture()
  f.run('globalThis.PerformancePaintTiming=class {};performance.getEntriesByType=()=>[]')
  f.tap('play');await f.advance(120)
  f.visible(false);f.visible(true)
  f.run('performance.getEntriesByType=()=>[{}]')
  await f.advance(600)
  assert.equal(f.nodes.length,0)
  f.tap('play');await f.advance(75)
  assert.equal(f.nodes.length,1)
  assert.equal(f.contexts.length,2)
  assert.ok(f.contexts[1].resumeGesture)
})
