// Shared by the offline FLAC index and the hosted MP3 player. No autoplay on unlock.
'use strict'

function createPlayback({load, changed, ended}) {
  let ctx, source, pending, base = 0, position = 0, generation = 0
  let looping = false
  let message = '', lastError = '', interruption = '', loading = 'Idle', decoding = 'Idle'
  let lastTime = 0, movedAt = 0, advanced = false, lastContext = '', clip = ''
  const buffers = new Map()
  const appleMobile = /iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)

  function now() {
    return source ? Math.max(0, ctx.currentTime - base) % source.loopEnd : position
  }

  // A cancelled decode cannot be stopped by Web Audio. Never let its completion
  // publish a buffer, change the UI or end a newer source.
  function stop() {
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
    stop()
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
    for (let i = 0; i < 32 && !signal.aborted; i++) {
      await new Promise(resolve => setTimeout(resolve, 25))
      if (signal.aborted) return
      if (c.state === 'running' && c.currentTime > before) {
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
    stop()
    clip = key
    position = offset
    looping = loop
    for (let attempt = 0; attempt < 2; attempt++) {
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
      'Last error: ' + (lastError || 'None')
    ].join('\n')
  }

  return {
    play, now, report,
    pause: stop,
    reset() { stop(); retire() },
    seek(t) { position = t },
    loop(enabled) { looping = enabled; if (source) source.loop = enabled },
    get active() { return !!(source || pending) },
    get playing() { return !!source },
    get busy() { return !!pending },
    get message() { return message }
  }
}

// No telemetry. The listener chooses whether to share the report.
function installAudioDiagnostics(audio, key, restart) {
  const panel = document.getElementById('audioDiagnostics')
  const output = document.createElement('pre')
  const copy = document.createElement('button')
  const reset = document.createElement('button')
  const notice = document.createElement('div')
  notice.setAttribute('role', 'status')
  copy.textContent = 'Copy report'
  reset.textContent = 'Reset audio and play'
  panel.append(output, copy, reset, notice)
  function refresh() {
    if (panel.open && !output.contains(window.getSelection()?.anchorNode)) {
      output.textContent = audio.report(key())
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
