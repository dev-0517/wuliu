<script setup>
import { nextTick, onMounted, ref, watch } from 'vue'
import api from '../api'

const messages = ref([])        // {role:'user'|'ai', content, time}
const input = ref('')
const loading = ref(false)
const listEl = ref(null)

// 对话记忆：按当前用户保存到本机，切页/刷新后继续接着聊
function storageKey() {
  try {
    const u = JSON.parse(localStorage.getItem('user') || '{}')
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
onMounted(scrollBottom)

function clearHistory() {
  messages.value = []
  localStorage.removeItem(MEM_KEY)
}

const suggestions = [
  '今天整体运营情况怎么样？',
  '目前有多少运单在运输中？',
  '车辆和司机的使用情况如何？',
  '有哪些异常运单需要处理？',
  '我的快递和支付记录有哪些？',
  '给我一份今日运营简报',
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

async function ask(q) {
  const question = (q || input.value).trim()
  if (!question || loading.value) return
  input.value = ''
  messages.value.push({ role: 'user', content: question, time: now() })
  loading.value = true
  await scrollBottom()

  try {
    const history = messages.value.slice(-7, -1).map((m) => ({
      role: m.role === 'ai' ? 'assistant' : 'user',
      content: m.content,
    }))
    const { answer } = await api.post('/ai/ask', { question, history }, { timeout: 60000 })
    messages.value.push({ role: 'ai', content: answer, time: now() })
  } catch (e) {
    messages.value.push({ role: 'ai', content: `请求失败：${e.message}`, time: now() })
  } finally {
    loading.value = false
    await scrollBottom()
  }
}
</script>

<template>
  <div class="ai-page">
    <header class="hero">
      <div class="hero-ico">✦</div>
      <div class="hero-text">
        <h1>AI 智能助手</h1>
        <p>平台实时数据 + 我的快递，一句话就能问</p>
        <div class="memory-bar">
          <span>记忆已开启 · 已保存 {{ messages.length }} 条对话</span>
          <button v-if="messages.length" @click="clearHistory">清空</button>
        </div>
      </div>
    </header>

    <div ref="listEl" class="chat-list">
      <div v-if="!messages.length" class="welcome">
        <div class="hello">你好，我是物流 AI 助手 👋</div>
        <div class="sub">可问平台实时概况，也可问你自己的快递和支付记录</div>
        <div class="scope-note">平台数据为汇总和近期记录；个人数据仅显示当前登录账号的订单</div>
        <div class="chips">
          <button v-for="s in suggestions" :key="s" class="chip" @click="ask(s)">{{ s }}</button>
        </div>
      </div>

      <div v-for="(m, i) in messages" :key="i" class="msg" :class="m.role">
        <div class="avatar" :class="m.role">{{ m.role === 'ai' ? '✦' : '我' }}</div>
        <div class="bubble" :class="m.role">
          <div v-if="m.role === 'ai'" class="md" v-html="renderMd(m.content)"></div>
          <template v-else>{{ m.content }}</template>
        </div>
        <span class="time">{{ m.time }}</span>
      </div>

      <div v-if="loading" class="msg ai">
        <div class="avatar ai">✦</div>
        <div class="bubble ai typing"><span></span><span></span><span></span></div>
      </div>
    </div>

    <div class="chat-input">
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
.memory-bar {
  display: flex; justify-content: space-between; align-items: center;
  margin-top: 7px; font-size: 11px; opacity: .92;
}
.memory-bar button {
  background: rgba(255, 255, 255, .2); color: #fff;
  border-radius: 10px; padding: 2px 9px; font-size: 11px;
}
.hero-ico {
  width: 40px; height: 40px; border-radius: 12px; flex-shrink: 0;
  background: rgba(255, 255, 255, .18);
  display: flex; align-items: center; justify-content: center; font-size: 22px;
}
.hero h1 { font-size: 16px; margin: 0 0 3px; }
.hero p { font-size: 11px; margin: 0; opacity: .88; }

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

.msg { display: flex; align-items: flex-end; gap: 8px; margin-bottom: 14px; }
.msg.user { flex-direction: row-reverse; }
.avatar {
  width: 30px; height: 30px; border-radius: 9px; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 600;
}
.avatar.ai { background: #eef2ff; color: #6366f1; }
.avatar.user { background: #4f46e5; color: #fff; }
.bubble {
  max-width: 78%; padding: 10px 12px; border-radius: 12px;
  font-size: 14px; line-height: 1.7; word-break: break-word;
}
.bubble.ai { background: #f5f6fa; border: 1px solid #e8ecf3; border-bottom-left-radius: 4px; }
.bubble.user { background: #4f46e5; color: #fff; border-bottom-right-radius: 4px; }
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
