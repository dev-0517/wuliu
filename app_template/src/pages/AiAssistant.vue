<script setup>
import { nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import api from '../api'
import SwitchBar from '../components/SwitchBar.vue'
import { onEvent } from '../realtime'

const groupItems = [
  { label: '消息', ico: '💬', path: '/chat' },
  { label: 'AI助手', ico: '✦', path: '/ai' },
]

const messages = ref([])        // {role:'user'|'ai'|'agent', content, time, id, tools}
const input = ref('')
const loading = ref(false)
const listEl = ref(null)
const sessionId = ref(null)
const streaming = ref(false)    // 当前是否正在流式输出
const customChips = ref([])
const humanMode = ref(false)    // 是否已转人工客服
let pollTimer = null            // 人工模式下轮询客服回复
const agentOnline = ref(true)   // 客服在线状态
const agentNotice = ref('')     // 客服状态提示语
const ocrBusy = ref(false)      // 拍单识别中
const ocrInput = ref(null)      // 拍照 input
let offRealtime = null          // 实时事件取消订阅

// 本地兜底：云端历史不可用时仍能保留对话
function storageKey() {
  try {
    const u = JSON.parse(localStorage.getItem('app_user') || '{}')
    return `wuliu_ai_messages_${u.id || u.username || 'guest'}`
  } catch {
    return 'wuliu_ai_messages_guest'
  }
}
const MEM_KEY = storageKey()
try {
  const saved = JSON.parse(localStorage.getItem(MEM_KEY) || '[]')
  if (Array.isArray(saved)) {
    messages.value = saved
      .filter(m => m && ['user', 'ai', 'agent'].includes(m.role) && typeof m.content === 'string')
      .slice(-40)
  }
} catch { /* 忽略损坏的旧记录 */ }
watch(messages, () => {
  localStorage.setItem(MEM_KEY, JSON.stringify(messages.value.slice(-40)))
}, { deep: true })
try { customChips.value = JSON.parse(localStorage.getItem(`${MEM_KEY}_chips`) || '[]') } catch { /* ignore */ }

// 云端历史：登录后优先从数据库加载，跨设备保留
function mapRole(role) {
  return role === 'assistant' ? 'ai' : role === 'agent' ? 'agent' : 'user'
}
onMounted(async () => {
  scrollBottom()
  try {
    const h = await api.get('/ai/history')
    sessionId.value = h.session_id || null
    humanMode.value = !!h.human_mode
    if (h.messages && h.messages.length) {
      messages.value = h.messages.map(m => ({
        role: mapRole(m.role), content: m.content, time: m.time, id: m.id,
      }))
    }
  } catch { /* 未登录或云端不可用，沿用本地 */ }
  markRead()   // 进入 AI 页即视为已读客服回复
  startPoll()
  loadAgentStatus()
  loadProfile()
  // 实时事件：客服回复/通知到达立即拉取，不必等轮询
  offRealtime = onEvent((p) => {
    if (['agent', 'unread'].includes(p.event)) { pollAgentReplies(); markRead() }
  })
})
onUnmounted(() => {
  if (pollTimer) clearInterval(pollTimer)
  if (offRealtime) offRealtime()
})

async function loadAgentStatus() {
  try {
    const s = await api.get('/agent/status')
    agentOnline.value = !!s.online
    agentNotice.value = s.notice || ''
  } catch { /* 静默 */ }
}

// 标记客服回复已读并刷新全局消息角标
async function markRead() {
  try {
    await api.post('/ai/agent/read', null, { params: sessionId.value ? { session_id: sessionId.value } : {} })
    window.dispatchEvent(new Event('ai-read'))
  } catch { /* 静默 */ }
}

// 人工模式下轮询云端：拉取客服(agent)回复，按 id 增量合并，避免重复
async function pollAgentReplies() {
  if (!humanMode.value || !sessionId.value || loading.value) return
  try {
    const h = await api.get('/ai/history', { params: { session_id: sessionId.value } })
    const cloud = (h.messages || []).filter(m => m.role === 'agent')
    let added = false
    for (const m of cloud) {
      if (!messages.value.some(x => x.id && x.id === m.id)) {
        messages.value.push({ role: 'agent', content: m.content, time: m.time, id: m.id })
        added = true
      }
    }
    if (added) { scrollBottom(); speak(cloud[cloud.length - 1].content); markRead() }
  } catch { /* 轮询失败静默 */ }
}
function startPoll() {
  if (pollTimer) clearInterval(pollTimer)
  pollTimer = setInterval(pollAgentReplies, 4000)
}

const suggestions = [
  '你好',
  '分析一下我的购物习惯',
  '我平时买什么东西最多？',
  '我的快递到哪了？',
  '我有哪些待支付订单？',
  '我的支付记录有哪些？',
  '附近有哪些网点？',
  '怎么下单寄快递？',
  '支付方式有哪些？',
]

// 购物习惯画像：进页面拉取一次，展示给对话前的速览卡
const profile = ref(null)
async function loadProfile() {
  try { profile.value = await api.get('/ai/my-profile') } catch { profile.value = null }
}

function profileSummary() {
  const p = profile.value
  if (!p) return ''
  const c = p['消费金额'] || {}
  const cats = (p['品类偏好'] || []).slice(0, 2).map(x => `${x['品类']}(${x['次数']}次)`).join('、')
  const slots = (p['消费时段'] || [])[0]
  const parts = []
  if (c['笔数']) parts.push(`已购 ${c['笔数']} 笔 · 均 ${c['平均客单价']} 元`)
  if (cats) parts.push(`偏爱 ${cats}`)
  if (slots) parts.push(`常在${slots['时段']}下单`)
  return parts.join(' · ')
}

function escapeHtml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

function inline(s) {
  return escapeHtml(s).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
}

// 轻量 Markdown：标题 / 列表 / 表格 / 段落
function renderMd(text) {
  const lines = text.split('\n')
  let html = ''
  let list = null
  let table = false
  const closeList = () => { if (list) { html += `</${list}>`; list = null } }
  const closeTable = () => { if (table) { html += '</tbody></table>'; table = false } }

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim()
    if (!line) { closeList(); closeTable(); continue }
    if (/^#{1,6}\s/.test(line)) {
      closeList(); closeTable()
      html += `<h4>${inline(line.replace(/^#{1,6}\s*/, ''))}</h4>`
    } else if (/^[-*]\s+/.test(line)) {
      closeTable()
      if (list !== 'ul') { closeList(); html += '<ul>'; list = 'ul' }
      html += `<li>${inline(line.replace(/^[-*]\s+/, ''))}</li>`
    } else if (/^\d+[.、]\s*/.test(line)) {
      closeTable()
      if (list !== 'ol') { closeList(); html += '<ol>'; list = 'ol' }
      html += `<li>${inline(line.replace(/^\d+[.、]\s*/, ''))}</li>`
    } else if (/^\|.+\|/.test(line)) {
      closeList()
      const cells = line.split('|').slice(1, -1).map((c) => c.trim())
      if (cells.every((c) => /^:?-{2,}:?$/.test(c))) continue
      if (!table) { html += '<div class="md-table"><table><tbody>'; table = true }
      html += '<tr>' + cells.map((c) => `<td>${inline(c)}</td>`).join('') + '</tr>'
    } else {
      closeList(); closeTable()
      html += `<p>${inline(line)}</p>`
    }
  }
  closeList(); closeTable()
  return html
}

async function scrollBottom() {
  await nextTick()
  if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight
}

function now() {
  const d = new Date()
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

// 流式请求：逐块接收 delta，打字机效果；失败自动降级到普通接口
async function askStream(question, history, onDelta, onTool) {
  const token = localStorage.getItem('app_token') || ''
  const resp = await fetch('/api/ai/ask/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` },
    body: JSON.stringify({ question, history, session_id: sessionId.value }),
  })
  if (!resp.ok || !resp.body) throw new Error(`HTTP ${resp.status}`)
  const reader = resp.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buf = ''
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    const blocks = buf.split('\n\n')
    buf = blocks.pop() || ''
    for (const b of blocks) {
      const line = b.split('\n').find(x => x.trim().startsWith('data:'))
      if (!line) continue
      let d
      try { d = JSON.parse(line.trim().slice(5).trim()) } catch { continue }
      if (d.error) throw new Error(d.error)
      if (d.tool) onTool?.(d.tool)
      if (d.delta) onDelta(d.delta)
    }
  }
}

async function ask(q) {
  const question = (q || input.value).trim()
  if (!question || loading.value) return
  input.value = ''
  messages.value.push({ role: 'user', content: question, time: now() })
  await scrollBottom()

  // 人工模式：只把消息提交给客服，不调用 AI
  if (humanMode.value) {
    try {
      const r = await api.post('/ai/message', { content: question, session_id: sessionId.value })
      if (r.session_id) sessionId.value = r.session_id
      messages.value.push({ role: 'agent', content: '已转交人工客服，请稍候，客服会在这里回复你。', time: now(), pending: true })
      await scrollBottom()
      setTimeout(pollAgentReplies, 800)  // 提交后立即尝试拉取一次
    } catch (e) {
      messages.value.push({ role: 'agent', content: `提交失败：${e.message}`, time: now() })
    }
    return
  }

  loading.value = true
  streaming.value = true

  const history = messages.value.slice(-7, -1).map((m) => ({
    role: m.role === 'ai' ? 'assistant' : 'user', content: m.content,
  }))
  const aiMsg = { role: 'ai', content: '', time: now(), tools: [], tool: '' }
  messages.value.push(aiMsg)
  let full = ''
  try {
    await askStream(question, history, (delta) => {
      full += delta
      aiMsg.content = full
      scrollBottom()
    }, (t) => {
      aiMsg.tool = t
      scrollBottom()
    })
    if (!full) throw new Error('流式返回为空')
  } catch (e) {
    // 降级：普通接口一次性返回
    aiMsg.content = ''
    try {
      const { answer } = await api.post('/ai/ask', { question, history, session_id: sessionId.value }, { timeout: 90000 })
      full = answer
      aiMsg.content = full
    } catch (e2) {
      full = `请求失败：${e2.message}`
      aiMsg.content = full
    }
  } finally {
    streaming.value = false
    loading.value = false
    await scrollBottom()
    speak(full)  // 语音播报回答
    // 云端留痕：拿会话 id 供下次续聊
    try {
      const r = await api.post('/ai/history', { question, answer: full, session_id: sessionId.value })
      if (r.session_id) sessionId.value = r.session_id
    } catch { /* 本地已存，忽略 */ }
  }
}

async function switchHuman(on) {
  try {
    const r = await api.post('/ai/human-mode', { enabled: on, session_id: sessionId.value })
    sessionId.value = r.session_id || sessionId.value
    humanMode.value = !!r.human_mode
    messages.value.push({
      role: 'agent', time: now(),
      content: on ? '已转人工客服，你的后续消息会直接提交给客服，客服会尽快在这里回复。'
                  : '已切换回 AI 助手，我可以继续为你实时查询和解答。',
    })
    await scrollBottom()
  } catch (e) {
    messages.value.push({ role: 'agent', content: `操作失败：${e.message}`, time: now() })
  }
}

function addChip() {
  const v = input.value.trim()
  if (!v) return
  customChips.value = [...new Set([...customChips.value, v])].slice(0, 8)
  localStorage.setItem(`${MEM_KEY}_chips`, JSON.stringify(customChips.value))
  input.value = ''
}

function removeChip(s) {
  customChips.value = customChips.value.filter(x => x !== s)
  localStorage.setItem(`${MEM_KEY}_chips`, JSON.stringify(customChips.value))
}

async function sendFeedback(m, rating) {
  if (!m.id) return
  m.feedback = rating
  try { await api.post('/ai/feedback', null, { params: { message_id: m.id, rating } }) } catch { /* ignore */ }
}

// 客服满意度评价（人工回复气泡下方）
async function rateAgent(m, rating) {
  if (!m.id) return
  m.agentRating = rating
  try { await api.post('/agent/rate', { message_id: m.id, rating, tags: '' }) } catch { /* ignore */ }
}

// AI 拍单识别：拍照 → 视觉模型识别单号 → 匹配真实运单
function pickWaybill() { ocrInput.value?.click() }
async function onWaybillChange(e) {
  const f = e.target.files?.[0]
  e.target.value = ''
  if (!f) return
  ocrBusy.value = true
  messages.value.push({ role: 'user', content: '[拍照识别快递单]' , time: now() })
  await nextTick(); scrollBottom()
  try {
    const dataUrl = await new Promise((resolve, reject) => {
      const r = new FileReader()
      r.onload = () => resolve(r.result)
      r.onerror = reject
      r.readAsDataURL(f)
    })
    const d = await api.post('/ai/ocr', { image: dataUrl }, { timeout: 90000 })
    let answer = d.message || '识别完成'
    if (d.matched) {
      answer = `识别到单号 **${d.waybill_no}**\n\n- 状态：${d.matched.status}\n- 货物：${d.matched.goods || '—'}\n- 收货地址：${d.matched.receiver || '—'}`
    }
    messages.value.push({ role: 'ai', content: answer, time: now() })
    if (voiceOn.value) speak(answer.replace(/[#*]/g, ''))
  } catch (err) {
    messages.value.push({ role: 'ai', content: `识别失败：${err.message}`, time: now() })
  } finally {
    ocrBusy.value = false
    await nextTick(); scrollBottom()
  }
}

// 语音输入：Web Speech API，不支持时静默降级为手动输入
const listening = ref(false)
const voiceOn = ref(true)   // 回答自动播报开关
const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition
let recog = null
if (SpeechRec) {
  recog = new SpeechRec()
  recog.lang = 'zh-CN'
  recog.interimResults = false
  recog.onresult = (e) => {
    const text = e.results[0][0].transcript
    input.value = text
    ask(text)
  }
  recog.onend = () => { listening.value = false }
  recog.onerror = () => { listening.value = false }
}
function toggleListen() {
  if (!recog) return
  if (listening.value) { recog.stop(); return }
  try { recog.start(); listening.value = true } catch { listening.value = false }
}
function speak(text) {
  if (!voiceOn.value || !window.speechSynthesis || !text) return
  window.speechSynthesis.cancel()
  const u = new SpeechSynthesisUtterance(text.replace(/[#*|>`]/g, '').slice(0, 500))
  u.lang = 'zh-CN'
  u.rate = 1
  window.speechSynthesis.speak(u)
}
</script>

<template>
  <div class="ai-page">
    <header class="hero">
      <div class="hero-ico">✦</div>
      <div class="hero-text">
        <h1>智运小助手</h1>
        <p>{{ humanMode ? '人工客服服务中 · 请留言' : '实时查快递 · 懂业务知识 · 边说边答' }}</p>
      </div>
      <button class="human-toggle" :class="{ on: humanMode }" @click="switchHuman(!humanMode)"
              :title="humanMode ? '切换回 AI 助手' : '转人工客服'">{{ humanMode ? '✕ 转回AI' : '☎ 转人工' }}</button>
      <button class="voice-toggle" :class="{ on: voiceOn }" @click="voiceOn = !voiceOn"
              :title="voiceOn ? '语音播报已开' : '语音播报已关'">{{ voiceOn ? '🔊' : '🔇' }}</button>
    </header>
    <div class="group-switch">
      <SwitchBar :items="groupItems" active="/ai" tone="solid" />
    </div>
    <div v-if="!agentOnline" class="agent-status">🔴 {{ agentNotice || '客服当前不在线，请留言，我们会尽快回复' }}</div>

    <div ref="listEl" class="chat-list">
      <div v-if="!messages.length" class="welcome">
        <div class="hello">你好，我是智运小助手 👋</div>
        <div class="sub">会查数据、懂业务知识，还能直接帮你查运单和网点</div>
        <div class="scope-note">回答基于实时数据与业务知识库；个人数据仅显示当前登录账号的订单</div>
        <div v-if="profileSummary()" class="profile-card" @click="ask('分析一下我的购物习惯')">
          <div class="profile-title">✦ 你的购物习惯速览 <span>点我让 AI 详细分析 ›</span></div>
          <div class="profile-line">{{ profileSummary() }}</div>
        </div>
        <div class="chips">
          <button v-for="s in suggestions" :key="s" class="chip" @click="ask(s)">{{ s }}</button>
          <button v-for="s in customChips" :key="'c'+s" class="chip custom" @click="ask(s)">{{ s }} <i @click.stop="removeChip(s)">×</i></button>
        </div>
        <div class="chip-add"><input v-model="input" placeholder="添加常用问题…" @keyup.enter="addChip" /><button @click="addChip">＋ 添加</button></div>
      </div>

      <div v-for="(m, i) in messages" :key="i" class="msg" :class="m.role">
        <div class="avatar" :class="m.role">{{ m.role === 'ai' ? '✦' : m.role === 'agent' ? '客' : '我' }}</div>
        <div class="bubble-wrap">
          <div class="bubble" :class="[m.role, { pending: m.pending }]">
            <span v-if="m.role === 'agent'" class="agent-label">人工客服</span>
            <div v-if="m.role === 'ai' && m.tool && !m.content" class="tool-hint">⚙ {{ m.tool }}</div>
            <div v-if="m.role === 'ai'" class="md" v-html="renderMd(m.content || (streaming && !m.tool ? '…' : ''))"></div>
            <template v-else>{{ m.content }}</template>
          </div>
          <div v-if="m.role === 'ai' && !streaming && m.content" class="fb">
            <button :class="{ on: m.feedback === 'up' }" @click="sendFeedback(m, 'up')">▲ 有用</button>
            <button :class="{ on: m.feedback === 'down' }" @click="sendFeedback(m, 'down')">▼ 待改进</button>
          </div>
          <div v-if="m.role === 'agent' && !streaming && m.id" class="fb agent-fb">
            <span>评价本次服务：</span>
            <button v-for="n in 5" :key="n" :class="{ on: m.agentRating === n }" @click="rateAgent(m, n)">{{ n }}★</button>
          </div>
        </div>
        <span class="time">{{ m.time }}</span>
      </div>

      <div v-if="loading && streaming && (!messages.length || messages[messages.length-1].content === '')" class="msg ai">
        <div class="avatar ai">✦</div>
        <div class="bubble ai typing"><span></span><span></span><span></span></div>
      </div>
    </div>

    <div class="chat-input">
      <input ref="ocrInput" type="file" accept="image/*" capture="camera" style="display:none" @change="onWaybillChange" />
      <button class="cam" :disabled="ocrBusy" @click="pickWaybill()" :title="ocrBusy ? '识别中…' : '拍照识别快递单'">{{ ocrBusy ? '⏳' : '📷' }}</button>
      <button v-if="SpeechRec" class="mic" :class="{ on: listening }" @click="toggleListen()"
              :title="listening ? '点击停止' : '点击说话'">{{ listening ? '⏹' : '🎤' }}</button>
      <input v-model="input" :placeholder="humanMode ? '给人工客服留言…' : '输入你的问题…'" @keyup.enter="ask()" />
      <button :disabled="loading || ocrBusy || !input.trim()" @click="ask()">发送</button>
    </div>
  </div>
</template>

<style scoped>
.ai-page {
  display: flex; flex-direction: column;
  width: 100%; max-width: 480px;
  height: 100vh; height: 100dvh;
  margin: 0 auto;
  padding-bottom: calc(58px + env(safe-area-inset-bottom));
  background: #f4f6fa;
  box-shadow: 0 0 24px rgba(15, 23, 42, .08);
}
.hero {
  display: flex; align-items: center; gap: 12px;
  margin: 10px 12px; padding: 14px 16px;
  border-radius: 14px; color: #fff;
  background: linear-gradient(120deg, #4f46e5, #7c3aed 60%, #a78bfa);
  box-shadow: 0 6px 16px rgba(79, 70, 229, .18);
}
.hero-text { flex: 1; min-width: 0; }
.hero-ico {
  width: 40px; height: 40px; border-radius: 12px; flex-shrink: 0;
  background: rgba(255, 255, 255, .18);
  display: flex; align-items: center; justify-content: center; font-size: 22px;
}
.hero h1 { font-size: 16px; margin: 0 0 3px; }
.hero p { font-size: 11px; margin: 0; opacity: .88; }
.voice-toggle {
  flex-shrink: 0; width: 34px; height: 34px; border: none; border-radius: 10px;
  background: rgba(255,255,255,.18); font-size: 16px; cursor: pointer;
}
.voice-toggle.on { background: rgba(255,255,255,.32); }
.human-toggle {
  flex-shrink: 0; padding: 0 9px; height: 34px; border: none; border-radius: 10px;
  background: rgba(255,255,255,.18); color: #fff; font-size: 11px; white-space: nowrap; cursor: pointer;
}
.human-toggle.on { background: rgba(255,255,255,.9); color: #4f46e5; font-weight: 600; }
.agent-status { margin: 8px 12px 0; padding: 8px 12px; background: #fef2f2; color: #dc2626; border-radius: 10px; font-size: 12px; }
.group-switch { margin: -2px 12px 0; padding: 0 2px; }

.chat-list {
  flex: 1; min-height: 0; overflow-y: auto;
  margin: 0 12px; padding: 16px 14px;
  background: #fff; border: 1px solid #e8ecf3; border-radius: 14px;
}
.welcome { text-align: center; padding: 26px 4px 12px; }
.hello { font-size: 16px; font-weight: 700; color: #1f2937; }
.sub { color: #94a3b8; font-size: 12px; margin: 8px 0 6px; }
.scope-note { color: #b0b7c3; font-size: 11px; line-height: 1.6; margin: 0 0 14px; }
.profile-card {
  text-align: left; margin: 0 0 14px; padding: 10px 12px;
  background: linear-gradient(120deg, #eef2ff, #f5f3ff); border: 1px solid #e0e7ff;
  border-radius: 12px; cursor: pointer;
}
.profile-title { font-size: 12px; font-weight: 700; color: #4f46e5; display: flex; align-items: center; }
.profile-title span { margin-left: auto; font-size: 10px; font-weight: 400; color: #818cf8; }
.profile-line { font-size: 11px; color: #64748b; margin-top: 5px; line-height: 1.6; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; }
.chip {
  border: 1px solid #e2e8f0; background: #f8fafc; border-radius: 999px;
  padding: 7px 12px; font-size: 12px; color: #475569; cursor: pointer;
}
.chip:hover { border-color: #6366f1; color: #4f46e5; background: #eef2ff; }
.chip.custom i { font-style: normal; color: #94a3b8; margin-left: 4px; }
.chip-add { display: flex; gap: 6px; justify-content: center; margin-top: 10px; }
.chip-add input { flex: 1; max-width: 220px; height: 32px; border: 1px solid #e2e8f0; border-radius: 8px; padding: 0 10px; font-size: 12px; outline: none; }
.chip-add button { height: 32px; padding: 0 10px; border: 1px solid #c7d2fe; border-radius: 8px; background: #eef2ff; color: #4f46e5; font-size: 12px; }

.msg { display: flex; align-items: flex-end; gap: 8px; margin-bottom: 14px; }
.bubble-wrap { max-width: 78%; }
.fb { display: flex; gap: 6px; margin-top: 4px; align-items: center; }
.fb button { border: none; background: transparent; color: #9ca3af; font-size: 11px; padding: 2px 4px; }
.fb button.on { color: #4f46e5; font-weight: 600; }
.agent-fb span { font-size: 11px; color: #9ca3af; }
.chat-input .cam { border: 1px solid #e5e7eb; background: #fff; border-radius: 10px; width: 38px; font-size: 17px; }
.msg.user { flex-direction: row-reverse; }
.avatar {
  width: 30px; height: 30px; border-radius: 9px; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 600;
}
.avatar.ai { background: #eef2ff; color: #6366f1; }
.avatar.user { background: #4f46e5; color: #fff; }
.bubble {
  width: 100%; padding: 10px 12px; border-radius: 12px;
  font-size: 14px; line-height: 1.7; word-break: break-word;
}
.bubble.ai { background: #f5f6fa; border: 1px solid #e8ecf3; border-bottom-left-radius: 4px; }
.bubble.user { background: #4f46e5; color: #fff; border-bottom-right-radius: 4px; }
.bubble.agent { background: #e7f7ef; border: 1px solid #a7dfc4; border-bottom-left-radius: 4px; }
.bubble.pending { opacity: .75; font-style: italic; }
.agent-label { display: block; font-size: 10px; color: #059669; font-weight: 600; margin-bottom: 3px; }
.avatar.agent { background: #10b981; }
.tool-hint { font-size: 12px; color: #4f46e5; padding: 2px 0; }
.time { font-size: 10px; color: #9ca3af; flex-shrink: 0; }
.bubble.typing { display: flex; gap: 5px; padding: 13px 15px; }
.bubble.typing span { width: 6px; height: 6px; border-radius: 50%; background: #a5b4fc; animation: blink 1.2s infinite; }
.bubble.typing span:nth-child(2) { animation-delay: .2s; }
.bubble.typing span:nth-child(3) { animation-delay: .4s; }
@keyframes blink { 0%, 60%, 100% { opacity: .3; transform: translateY(0); } 30% { opacity: 1; transform: translateY(-3px); } }

.md :deep(p) { margin: 4px 0; }
.md :deep(h4) { margin: 8px 0 5px; font-size: 14px; color: #4f46e5; }
.md :deep(ul), .md :deep(ol) { margin: 4px 0; padding-left: 18px; }
.md :deep(li) { margin: 3px 0; }
.md :deep(strong) { color: #4f46e5; }
.md :deep(.md-table) { margin: 6px 0; overflow-x: auto; }
.md :deep(table) { border-collapse: collapse; font-size: 12px; }
.md :deep(td) { border: 1px solid #e2e8f0; padding: 5px 9px; }
.md :deep(tr:first-child td) { background: #eef2ff; font-weight: 600; }

.chat-input { display: flex; gap: 8px; margin: 10px 12px 0; }
.chat-input .mic {
  width: 44px; height: 44px; flex-shrink: 0; border: 1px solid #dbe2ec; border-radius: 10px;
  background: #fff; font-size: 18px; cursor: pointer;
}
.chat-input .mic.on { background: #fee2e2; border-color: #f87171; }
.chat-input input {
  flex: 1; min-width: 0; height: 44px; border: 1px solid #dbe2ec; border-radius: 10px;
  padding: 0 14px; font-size: 16px; outline: none; background: #fff;
}
.chat-input input:focus { border-color: #4f46e5; box-shadow: 0 0 0 3px #eef2ff; }
.chat-input button {
  width: 72px; height: 44px; border: none; border-radius: 10px;
  background: #4f46e5; color: #fff; font-size: 14px; flex-shrink: 0;
}
.chat-input button:disabled { opacity: .5; }
</style>
