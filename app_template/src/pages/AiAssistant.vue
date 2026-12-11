<script setup>
import { nextTick, onMounted, ref, watch } from 'vue'
import api from '../api'

const messages = ref([])        // {role:'user'|'ai', content, time, id, tools}
const input = ref('')
const loading = ref(false)
const listEl = ref(null)
const sessionId = ref(null)
const streaming = ref(false)    // 当前是否正在流式输出
const customChips = ref([])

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
      .filter(m => m && ['user', 'ai'].includes(m.role) && typeof m.content === 'string')
      .slice(-40)
  }
} catch { /* 忽略损坏的旧记录 */ }
watch(messages, () => {
  localStorage.setItem(MEM_KEY, JSON.stringify(messages.value.slice(-40)))
}, { deep: true })
try { customChips.value = JSON.parse(localStorage.getItem(`${MEM_KEY}_chips`) || '[]') } catch { /* ignore */ }

// 云端历史：登录后优先从数据库加载，跨设备保留
onMounted(async () => {
  scrollBottom()
  try {
    const h = await api.get('/ai/history')
    if (h.messages && h.messages.length) {
      sessionId.value = h.session_id
      messages.value = h.messages.map(m => ({
        role: m.role === 'assistant' ? 'ai' : 'user', content: m.content, time: m.time,
      }))
    }
  } catch { /* 未登录或云端不可用，沿用本地 */ }
})

const suggestions = [
  '你好',
  '我的快递到哪了？',
  '我有哪些待支付订单？',
  '我的支付记录有哪些？',
  '附近有哪些网点？',
  '怎么下单寄快递？',
  '支付方式有哪些？',
]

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
  loading.value = true
  streaming.value = true
  await scrollBottom()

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
        <p>实时查快递 · 懂业务知识 · 边说边答</p>
      </div>
      <button class="voice-toggle" :class="{ on: voiceOn }" @click="voiceOn = !voiceOn"
              :title="voiceOn ? '语音播报已开' : '语音播报已关'">{{ voiceOn ? '🔊' : '🔇' }}</button>
    </header>

    <div ref="listEl" class="chat-list">
      <div v-if="!messages.length" class="welcome">
        <div class="hello">你好，我是智运小助手 👋</div>
        <div class="sub">会查数据、懂业务知识，还能直接帮你查运单和网点</div>
        <div class="scope-note">回答基于实时数据与业务知识库；个人数据仅显示当前登录账号的订单</div>
        <div class="chips">
          <button v-for="s in suggestions" :key="s" class="chip" @click="ask(s)">{{ s }}</button>
          <button v-for="s in customChips" :key="'c'+s" class="chip custom" @click="ask(s)">{{ s }} <i @click.stop="removeChip(s)">×</i></button>
        </div>
        <div class="chip-add"><input v-model="input" placeholder="添加常用问题…" @keyup.enter="addChip" /><button @click="addChip">＋ 添加</button></div>
      </div>

      <div v-for="(m, i) in messages" :key="i" class="msg" :class="m.role">
        <div class="avatar" :class="m.role">{{ m.role === 'ai' ? '✦' : '我' }}</div>
        <div class="bubble-wrap">
          <div class="bubble" :class="m.role">
            <div v-if="m.role === 'ai' && m.tool && !m.content" class="tool-hint">⚙ {{ m.tool }}</div>
            <div v-if="m.role === 'ai'" class="md" v-html="renderMd(m.content || (streaming && !m.tool ? '…' : ''))"></div>
            <template v-else>{{ m.content }}</template>
          </div>
          <div v-if="m.role === 'ai' && !streaming && m.content" class="fb">
            <button :class="{ on: m.feedback === 'up' }" @click="sendFeedback(m, 'up')">▲ 有用</button>
            <button :class="{ on: m.feedback === 'down' }" @click="sendFeedback(m, 'down')">▼ 待改进</button>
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
      <button v-if="SpeechRec" class="mic" :class="{ on: listening }" @click="toggleListen()"
              :title="listening ? '点击停止' : '点击说话'">{{ listening ? '⏹' : '🎤' }}</button>
      <input v-model="input" placeholder="输入你的问题…" @keyup.enter="ask()" />
      <button :disabled="loading || !input.trim()" @click="ask()">发送</button>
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

.chat-list {
  flex: 1; min-height: 0; overflow-y: auto;
  margin: 0 12px; padding: 16px 14px;
  background: #fff; border: 1px solid #e8ecf3; border-radius: 14px;
}
.welcome { text-align: center; padding: 26px 4px 12px; }
.hello { font-size: 16px; font-weight: 700; color: #1f2937; }
.sub { color: #94a3b8; font-size: 12px; margin: 8px 0 6px; }
.scope-note { color: #b0b7c3; font-size: 11px; line-height: 1.6; margin: 0 0 14px; }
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
.fb { display: flex; gap: 6px; margin-top: 4px; }
.fb button { border: none; background: transparent; color: #9ca3af; font-size: 11px; padding: 2px 4px; }
.fb button.on { color: #4f46e5; font-weight: 600; }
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
