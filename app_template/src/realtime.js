// APP 实时通信：WebSocket 长连接 + 浏览器通知，失败自动降级（页面仍有轮询兜底）
const listeners = new Set()
let socket = null
let retryTimer = null
let notifyOn = false

function proto() { return location.protocol === 'https:' ? 'wss' : 'ws' }
function host() { return location.host }

export function onEvent(fn) {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

function emit(payload) {
  listeners.forEach(fn => {
    try { fn(payload) } catch { /* 单个监听失败不影响其他 */ }
  })
}

function browserNotify(title, body) {
  if (!notifyOn) return
  try {
    if ('Notification' in window && Notification.permission === 'granted') {
      new Notification(title, { body, icon: '/app/favicon.svg' })
    }
  } catch { /* 忽略通知失败 */ }
}

export function enableNotify() {
  if (!('Notification' in window)) return Promise.resolve(false)
  if (Notification.permission === 'granted') { notifyOn = true; return Promise.resolve(true) }
  return Notification.requestPermission().then(p => { notifyOn = p === 'granted'; return notifyOn })
}
export function isNotifyOn() { return notifyOn }

export function connect() {
  const token = localStorage.getItem('app_token')
  if (!token || socket) return
  try {
    const ws = new WebSocket(`${proto()}://${host()}/api/ws?token=${encodeURIComponent(token)}`)
    socket = ws
    ws.onmessage = (e) => {
      let p
      try { p = JSON.parse(e.data) } catch { return }
      emit(p)
      if (p.event === 'notice' || p.event === 'agent') {
        browserNotify(p.data?.title || '智运到家', p.data?.content || p.data?.preview || '你有一条新消息')
      }
    }
    ws.onclose = () => {
      socket = null
      clearTimeout(retryTimer)
      retryTimer = setTimeout(connect, 5000) // 断线重连
    }
    ws.onerror = () => { try { ws.close() } catch { /* ignore */ } }
  } catch {
    socket = null
    clearTimeout(retryTimer)
    retryTimer = setTimeout(connect, 8000)
  }
}

export function disconnect() {
  clearTimeout(retryTimer)
  if (socket) { try { socket.close() } catch { /* ignore */ } socket = null }
}
