// Shared by the offline FLAC index and the hosted MP3 player. No autoplay on unlock.
'use strict'

// Keep only numeric observations and clip IDs in this tab. Counters can include
// output startup and can arrive late. No observation drives playback recovery.
function createPlaybackLog() {
  let current, frameId, starts = 0, retries = 0, marked = ''
  const recent = []
  const ms = n => Number.isFinite(n) ? (1000*n).toFixed(1) + ' ms' : 'unavailable'
  function read(obj, prop) {
    try { return obj?.[prop] ?? undefined } catch { return undefined }
  }
  function counters(c) {
    const stats = read(c, 'playbackStats') || read(c, 'playoutStats')
    return {events:read(stats, 'underrunEvents'), duration:read(stats, 'underrunDuration')}
  }
  function delta(end, start = {events:0, duration:0}) {
    if (!end || !start) return 'unavailable'
    const count = end.events-start.events, duration = end.duration-start.duration
    return (Number.isFinite(count) && count >= 0 ? count : 'unavailable') +
      ' / ' + ms(duration >= 0 ? duration : undefined)
  }
  function frame() {
    if (!current) return
    const t = performance.now()
    if (!document.hidden && current.frame != null) {
      const gap = t-current.frame
      current.maxFrame = Math.max(current.maxFrame, gap)
      if (gap > 50) {
        current.gaps++
        current.lastGap = t-current.started
      }
    }
    current.frame = document.hidden ? null : t
    frameId = requestAnimationFrame(frame)
  }
  function visibility() {
    if (current) current.frame = current.wall = null
  }
  function sample(c) {
    const p = current
    if (!p || !c) return
    const t = performance.now(), clock = c.currentTime
    const next = counters(c)
    // This is an observation interval, not a timestamp for the sound.
    if (next.events > p.end.events || next.duration > p.end.duration) {
      p.lastIncrease = Math.max(0,p.elapsed).toFixed(2) + '–' +
        Math.max(0,clock-p.when).toFixed(2) + ' s'
    }
    p.end = next
    p.output = read(c, 'outputLatency')
    p.elapsed = clock-p.when
    if (!p.early && p.elapsed >= 2) {
      p.early = p.end
      p.split = p.elapsed
    }
    if (document.hidden) return
    if (p.wall != null && t-p.wall >= 100) {
      const drift = Math.abs((clock-p.clock)*1000 - (t-p.wall))
      p.maxDrift = Math.max(p.maxDrift ?? 0, drift)
      if (drift > 50) {
        p.jumps++
        p.lastJump = t-p.started
      }
    } else if (p.wall != null) return
    p.wall = t
    p.clock = clock
  }
  function start(c, {session, key, offset, when, requested, loaded, mode, retry}) {
    const t = performance.now()
    const initial = counters(c)
    current = {
      number:++starts, session, key, offset, when, loaded, mode, retry, started:t, rate:c.sampleRate,
      setup:Math.round(t-requested), initial, end:initial, base:read(c, 'baseLatency'),
      output:read(c, 'outputLatency'), elapsed:c.currentTime-when, gaps:0, jumps:0,
      maxFrame:0, frame:t, wall:t, clock:c.currentTime, status:'playing'
    }
    recent.unshift(current)
    if (recent.length > 5) recent.pop()
    frameId = requestAnimationFrame(frame)
  }
  function finish(c, reason) {
    if (!current) return
    sample(c)
    current.status = reason
    current = null
    cancelAnimationFrame(frameId)
  }
  function describe(p) {
    const time = Math.max(0,p.elapsed).toFixed(2)
    const observed = t => t == null ? '' : ' · last at +' + (t/1000).toFixed(2) + ' s'
    const lines = [
      '#' + p.number + ' · ' + p.key + ' · session ' + p.session + ' · ' + p.status +
        (p.retry ? ' after retry' : '') + ' · ' + p.mode + ' · ' + p.rate + ' Hz',
      p.loaded + ' · start in ' + p.setup + ' ms · offset ' + p.offset.toFixed(2) + ' s · elapsed ' + time + ' s',
      'Underruns (events / time) at start: ' + delta(p.initial) + ' · added: ' + delta(p.end,p.initial),
      'Latency (base / output): ' + ms(p.base) + ' / ' + ms(p.output),
      'Visible frame gaps >50 ms: ' + p.gaps + ' · longest: ' + (p.maxFrame ? Math.round(p.maxFrame)+' ms' : '—') + observed(p.lastGap),
      'Clock differences >50 ms: ' + p.jumps + ' · largest: ' + (p.maxDrift == null ? '—' : Math.round(p.maxDrift)+' ms') + observed(p.lastJump)
    ]
    if (p.early) lines.splice(3,0,'First ' + p.split.toFixed(2) + ' s: ' +
      delta(p.early,p.initial) + ' · later: ' + delta(p.end,p.early))
    if (p.lastIncrease) lines.push('Last counter increase observed at elapsed ' + p.lastIncrease)
    return lines.join('\n')
  }
  function report(c) {
    sample(c)
    return [
      'Source starts: ' + starts + ' · automatic retries: ' + retries,
      'Session underruns (events / time): ' + (c ? delta(counters(c)) : '—'),
      marked, recent.length ? 'Recent plays · newest first\n' + recent.map(describe).join('\n\n') : ''
    ].filter(Boolean).join('\n\n')
  }
  function mark(c, position) {
    if (!recent.length) return false
    sample(c)
    marked = 'Listener marked a skip · ' + new Date().toLocaleTimeString() +
      (current ? ' · clip position ' + position.toFixed(2) + ' s' : ' · after playback') +
      '\n' + describe(recent[0])
    return true
  }
  function loop(enabled) {
    if (current) current.mode = enabled ? 'repeat' : 'single'
  }
  return {start, sample, finish, visibility, report, mark, loop, retry() { retries++ }}
}

function createPlayback({load, changed, ended}) {
  let ctx, source, pending, base = 0, position = 0, generation = 0
  let readyAt = 0, looping = false
  let message = '', lastError = '', interruption = '', loading = 'Idle', decoding = 'Idle'
  let lastTime = 0, movedAt = 0, advanced = false, lastContext = '', clip = ''
  const log = createPlaybackLog()
  const buffers = new Map()
  const appleMobile = /iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)

  function now() {
    return source ? Math.max(0, ctx.currentTime - base) % source.loopEnd : position
  }

  // A cancelled decode cannot be stopped by Web Audio. Never let its completion
  // publish a buffer, change the UI or end a newer source.
  function stop(reason = 'paused') {
    log.finish(ctx, reason)
    position = now()
    if (pending) {
      if (loading === 'Loading') loading = 'Cancelled'
      if (decoding === 'Decoding') decoding = 'Cancelled'
    }
    pending?.abort()
    pending = null
    if (source) {
      source.onended = null
      try { source.stop() } catch {}
      source.disconnect()
      source = null
    }
    message = ''
  }

  function retire() {
    if (!ctx) return
    const old = ctx
    lastContext = old.state + ' at ' + old.sampleRate + ' Hz'
    ctx = null
    old.onstatechange = null
    buffers.clear()
    // Never wait for a damaged context to close on the next user gesture.
    if (old.state !== 'closed') {
      try { old.close().catch(() => {}) } catch {}
    }
  }

  function interrupt(reason) {
    if (!ctx) return
    const active = source || pending
    interruption = new Date().toLocaleTimeString() + ' · ' + reason + ' · ' + ctx.state
    stop(reason)
    retire()
    if (active) message = 'Audio paused. Tap Play to continue from here.'
    changed()
  }

  function sampleClock() {
    const time = ctx.currentTime
    if (time > lastTime) {
      movedAt = performance.now()
      advanced = true
    }
    lastTime = time
    return performance.now() - movedAt > 1200
  }

  // A running context can lose its output route when iOS locks. Retire it
  // even if its clock still ticks. Leave healthy desktop background tabs alone.
  function visibility() {
    log.visibility()
    if (!ctx) return
    if (appleMobile) interrupt(document.hidden ? 'Page hidden' : 'Returned to page')
    else if (!document.hidden && (ctx.state !== 'running' || sampleClock())) interrupt('Returned to page')
  }
  document.addEventListener('visibilitychange', visibility)
  window.addEventListener('pagehide', () => interrupt('Page hidden'))
  window.addEventListener('pageshow', event => {
    if (event.persisted) interrupt('Page restored')
  })

  function monitor() {
    if (!ctx || document.hidden) return
    const stalled = sampleClock()
    log.sample(ctx)
    if (source && (ctx.state !== 'running' || stalled)) {
      if (stalled) lastError = clip + ' · Audio clock stopped during playback'
      interrupt(stalled ? 'Clock stopped' : 'Audio interrupted')
    }
  }
  setInterval(monitor, 350)

  function context() {
    if (ctx && (ctx.state !== 'running' || sampleClock())) retire()
    if (ctx) return ctx
    try { if (navigator.audioSession) navigator.audioSession.type = 'playback' } catch {}
    const c = new AudioContext()
    ctx = c
    generation++
    lastTime = c.currentTime
    // Chrome on Windows can report an output glitch in the first few device
    // callbacks. Count progress from context creation, including clip loading.
    readyAt = lastTime + .050
    advanced = false
    movedAt = performance.now()
    c.onstatechange = () => {
      if (ctx !== c) return
      if (c.state === 'closed' || c.state === 'interrupted' ||
          (source && c.state === 'suspended')) interrupt('Audio ' + c.state)
    }
    return c
  }

  function bounded(task, signal, ms, description) {
    return new Promise((resolve, reject) => {
      const cancel = () => finish(reject, Error('Cancelled'))
      const timer = setTimeout(() => finish(reject, Error(description + ' timed out')), ms)
      function finish(done, value) {
        clearTimeout(timer)
        signal.removeEventListener('abort', cancel)
        done(value)
      }
      signal.addEventListener('abort', cancel, {once:true})
      Promise.resolve(task).then(v => finish(resolve, v), e => finish(reject, e))
      if (signal.aborted) cancel()
    })
  }

  async function checkClock(c, signal) {
    const before = c.currentTime
    // A very early Play can beat Chrome's first paint. Let the listener see
    // the opening frame before starting the music. Resume already ran in the
    // gesture. Never wait on a hidden page, missing paint API or late report.
    const opening = generation === 1 && performance.now() < 650 &&
      typeof PerformancePaintTiming !== 'undefined'
    for (let i = 0; i < 32 && !signal.aborted; i++) {
      await new Promise(resolve => setTimeout(resolve, 25))
      if (signal.aborted) return
      if (c.state === 'running' && c.currentTime > before && c.currentTime >= readyAt) {
        if (opening && !document.hidden && i < 14 && performance.now() < 650 &&
            !performance.getEntriesByType('paint').length) continue
        sampleClock()
        return
      }
    }
    throw Error('Audio clock did not advance (' + c.state + ')')
  }

  async function decode(c, key, signal) {
    if (buffers.has(key)) {
      loading = 'Cached'
      decoding = 'Ready'
      return buffers.get(key)
    }
    loading = 'Loading'
    decoding = 'Waiting'
    let bytes
    try {
      bytes = await bounded(load(key, signal), signal, 15000, 'Clip load')
      if (signal.aborted) return
      loading = 'Loaded'
      decoding = 'Decoding'
      const buffer = await bounded(c.decodeAudioData(bytes), signal, 10000, 'Audio decode')
      if (signal.aborted) return
      decoding = 'Ready'
      if (buffers.size >= 4) buffers.delete(buffers.keys().next().value)
      buffers.set(key, buffer)
      return buffer
    } catch (error) {
      if (!signal.aborted) {
        if (bytes) decoding = 'Failed'
        else loading = 'Failed'
      }
      throw error
    }
  }

  async function play({key, offset, duration, loop, join, startDelay=0}) {
    const requested = performance.now()
    stop('replaced')
    clip = key
    position = offset
    looping = loop
    for (let attempt = 0; attempt < 2; attempt++) {
      if (attempt) log.retry()
      const job = pending = new AbortController()
      const signal = job.signal
      message = attempt ? 'Restarting audio…' : 'Starting audio…'
      loading = decoding = 'Waiting'
      try {
        const c = context()
        // Start/resume in the tap handler, before any await or network request.
        const ready = bounded(c.resume(), signal, 1500, 'Audio resume')
        const decoded = decode(c, key, signal)
        changed()
        const [, buffer] = await Promise.all([ready, decoded])
        if (signal.aborted) return
        // Probe after decoding. A slow request may have outlived a healthy resume.
        await checkClock(c, signal)
        if (signal.aborted) return
        const node = source = c.createBufferSource()
        node.buffer = buffer
        node.connect(c.destination)
        node.loopEnd = Math.min(duration, buffer.duration)
        node.loop = join || looping
        node.onended = () => {
          if (source !== node) return
          log.finish(c, 'ended')
          node.disconnect()
          source = null
          position = 0
          ended()
        }
        // An optional startup margin belongs outside the sample-accurate loop.
        const when = c.currentTime + (offset === 0 ? startDelay : 0)
        base = when - offset
        node.start(when, offset)
        if (join) node.stop(when + (offset >= duration - 4 ? duration - offset + 4 : 4 - offset))
        log.start(c, {session:generation, key, offset, when, requested, loaded:loading,
          mode:join ? 'join' : looping ? 'repeat' : 'single', retry:attempt})
        pending = null
        message = ''
        changed()
        return
      } catch (error) {
        if (signal.aborted) return
        const badClip = loading === 'Failed' || decoding === 'Failed'
        lastError = new Date().toLocaleTimeString() + ' · ' + key + ' · ' +
          (error.name || 'Error') + ' · ' + error.message
        stop()
        position = offset
        if (!badClip) retire()
        // Allow one replacement for a frozen context. Safari may require a
        // fresh gesture, in which case the next Play starts synchronously.
        if (!badClip && !attempt && error.name !== 'NotAllowedError' && !document.hidden) continue
        message = loading === 'Failed' ? 'Could not load this clip. ' + error.message + ' Tap Play to retry.'
          : decoding === 'Failed' ? 'Could not decode this clip. Tap Play to reload it.'
          : 'Audio did not start. Tap Play to start a fresh audio session. If it stays silent, open Audio diagnostics.'
        changed()
        return
      }
    }
  }

  function report(key) {
    const stalled = ctx && sampleClock()
    return [
      'Clip: ' + key,
      'Playback: ' + (pending ? 'Starting' : source ? 'Playing' : 'Stopped') + ' at ' + now().toFixed(3) + ' s',
      'Context: ' + (ctx?.state || 'None') + ' · session ' + generation,
      'Sample rate: ' + (ctx ? ctx.sampleRate + ' Hz' : '—'),
      'Clock: ' + (!ctx ? 'Inactive' : (stalled ? 'Stalled' : advanced ? 'Advancing' : 'Checking') +
        ' · ' + ctx.currentTime.toFixed(3) + ' s'),
      'Load: ' + (key === clip ? loading : 'Idle') + ' · Decode: ' + (key === clip ? decoding : 'Idle'),
      'Page: ' + document.visibilityState,
      'Last interruption: ' + (interruption || 'None'),
      'Previous context: ' + (lastContext || 'None'),
      'Last error: ' + (lastError || 'None'),
      log.report(ctx)
    ].join('\n')
  }

  return {
    play, now, report,
    markSkip() { return log.mark(ctx, now()) },
    pause: stop,
    reset() { stop('reset'); retire() },
    seek(t) { position = t },
    loop(enabled) {
      looping = enabled
      if (source) source.loop = enabled
      log.loop(enabled)
    },
    get active() { return !!(source || pending) },
    get playing() { return !!source },
    get busy() { return !!pending },
    get message() { return message }
  }
}

// No telemetry. The listener chooses whether to share the report.
function installAudioDiagnostics(audio, key, restart) {
  const panel = document.getElementById('audioDiagnostics')
  const summary = panel.querySelector?.('summary')
  if (summary) summary.textContent = 'Audio diagnostics · Heard a skip?'
  const output = document.createElement('pre')
  const copy = document.createElement('button')
  const reset = document.createElement('button')
  const notice = document.createElement('div')
  notice.setAttribute('role', 'status')
  copy.textContent = 'Copy report'
  reset.textContent = 'Reset audio and play'
  const mark = document.createElement('button')
  const hint = document.createElement('p')
  mark.textContent = 'I heard a skip'
  hint.textContent = 'Nothing is sent automatically. Copy the report before reloading. It includes your latest mark and five recent plays. Startup counts can include silence. Late frames can affect the picture alone.'
  panel.append(mark, copy, reset, notice, hint, output)
  mark.onclick = () => {
    notice.textContent = audio.markSkip() ? 'Marked. You can replay before copying the report.' : 'Play a clip first.'
    refresh()
  }
  function refresh() {
    if (panel.open && !output.contains(window.getSelection()?.anchorNode)) {
      const report = audio.report(key())
      if (output.textContent !== report) output.textContent = report
    }
  }
  panel.ontoggle = refresh
  setInterval(refresh, 500)
  copy.onclick = async () => {
    output.textContent = audio.report(key())
    try {
      await navigator.clipboard.writeText(output.textContent)
      notice.textContent = 'Copied.'
    } catch {
      notice.textContent = 'Select the report to copy it, or take a screenshot.'
    }
  }
  reset.onclick = () => {
    notice.textContent = ''
    const t = audio.now()
    audio.reset()
    restart(t)
    refresh()
  }
}
