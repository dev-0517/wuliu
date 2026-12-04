<script setup>
import { onMounted, onUnmounted, ref, computed, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '../api'

const route = useRoute()
const router = useRouter()
const me = JSON.parse(localStorage.getItem('app_user') || '{}')
const toast = ref('')
function toastMsg(m) { toast.value = m; setTimeout(() => { if (toast.value === m) toast.value = '' }, 2500) }

const conversations = ref([])
const contacts = ref([])
const kw = ref('')
const messages = ref([])
const peerId = ref(null)
const peerName = ref('')
const isAI = ref(false)
const text = ref('')
const sending = ref(false)
const listEl = ref(null)
const imgInput = ref(null)
const videoInput = ref(null)
const fileInput = ref(null)
let timer = null

async function loadConversations() {
  try { conversations.value = await api.get('/mobile/chat/conversations') }
  catch (e) { toastMsg(e.message) }
}

async function loadContacts() {
  try { contacts.value = await api.get('/mobile/chat/contacts') }
  catch { /* 静默失败，不影响会话列表 */ }
}

// 搜索：按昵称或手机号过滤（空关键词时展示全部会话）
const filteredConvs = computed(() => {
  const k = kw.value.trim().toLowerCase()
  if (!k) return conversations.value
  return conversations.value.filter(c => (c.display_name || '').toLowerCase().includes(k))
})
const matchedUsers = computed(() => {
  const k = kw.value.trim().toLowerCase()
  if (!k) return []
  return contacts.value.filter(c => {
    const name = (c.display_name || '').toLowerCase()
    const phone = (c.phone || '')
    return name.includes(k) || (phone && phone.includes(kw.value.trim()))
  })
})

async function openChat(peer) {
  peerId.value = peer.id
  peerName.value = peer.display_name
  isAI.value = !!peer.is_ai
  await loadMessages()
  router.replace(`/chat/${peer.id}`)
}

async function loadMessages(silent = false) {
  if (peerId.value == null) return
  try {
    const rows = await api.get(`/mobile/chat/messages/${peerId.value}`)
    if (rows.length !== messages.value.length || !silent) {
      messages.value = rows
      scrollBottom()
    }
  } catch (e) { if (!silent) toastMsg(e.message) }
}

function scrollBottom() {
  nextTick(() => { if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight })
}

async function sendText() {
  const content = text.value.trim()
  if (!content || sending.value) return
  sending.value = true
  text.value = ''
  try {
    await api.post('/mobile/chat/send', { receiver_id: peerId.value, content, msg_type: 'text' })
    await loadMessages()
    if (isAI.value) toastMsg('AI 助手已回复')
  } catch (e) { toastMsg(e.message); text.value = content }
  finally { sending.value = false }
}

async function sendFile(kind, event) {
  const f = event.target.files?.[0]
  event.target.value = ''
  if (!f) return
  sending.value = true
  toastMsg('正在上传…')
  try {
    const fd = new FormData()
    fd.append('file', f)
    fd.append('kind', kind)
    const up = await api.post('/mobile/chat/upload', fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 60000 })
    await api.post('/mobile/chat/send', {
      receiver_id: peerId.value, msg_type: kind,
      content: kind === 'file' ? f.name : '', file_url: up.url, file_name: up.file_name,
    })
    await loadMessages()
    if (isAI.value) toastMsg('AI 助手已收到文件并回复')
  } catch (e) { toastMsg(e.message) }
  finally { sending.value = false }
}

function back() { peerId.value = null; router.replace('/chat'); loadConversations(); loadContacts() }

function mediaUrl(u) { return u.startsWith('http') ? u : u }

onMounted(async () => {
  await loadConversations()
  loadContacts()
  const pid = route.params.peerId
  if (pid != null) {
    const found = conversations.value.find(c => String(c.id) === String(pid))
    await openChat(found || { id: Number(pid), display_name: `用户${pid}`, is_ai: Number(pid) === 0 })
  }
  timer = setInterval(() => { if (peerId.value != null) loadMessages(true); else loadConversations() }, 4000)
})
onUnmounted(() => { clearInterval(timer) })
</script>

<template>
  <div class="chat">
    <!-- 会话列表 -->
    <div v-if="peerId == null" class="wrap">
      <div class="hd">
        <h1>消息</h1>
        <p>与好友聊天 · 文件互传 · AI 智能问答</p>
      </div>
      <div class="search-bar">
        <input v-model="kw" type="search" placeholder="搜索昵称或手机号，添加聊天" />
      </div>
      <!-- 搜索到的用户（昵称/手机号匹配），点击直接开聊 -->
      <template v-if="kw.trim()">
        <div v-if="matchedUsers.length" class="search-tip">找到 {{ matchedUsers.length }} 位用户</div>
        <div v-for="c in matchedUsers" :key="'u' + c.id" class="conv" @click="openChat(c)">
          <div class="avatar" :class="{ ai: c.is_ai }">{{ c.is_ai ? '🤖' : (c.display_name || '用')[0] }}</div>
          <div class="conv-main">
            <div class="conv-top"><b>{{ c.display_name }}</b></div>
            <div class="conv-last">{{ c.is_ai ? 'AI 智能问答' : (c.phone ? '📱 ' + c.phone : '点击开始聊天') }}</div>
          </div>
        </div>
        <div v-if="!matchedUsers.length" class="empty">没有匹配「{{ kw }}」的用户，试试昵称或手机号</div>
      </template>
      <template v-else>
        <div v-if="!conversations.length" class="empty">还没有会话，在上方搜索昵称或手机号添加聊天</div>
        <div v-for="c in filteredConvs" :key="c.id" class="conv" @click="openChat(c)">
          <div class="avatar" :class="{ ai: c.is_ai }">{{ c.is_ai ? '🤖' : (c.display_name || '用')[0] }}</div>
          <div class="conv-main">
            <div class="conv-top"><b>{{ c.display_name }}</b><span>{{ c.time }}</span></div>
            <div class="conv-last">{{ c.last || '开始聊天吧' }}</div>
          </div>
          <span v-if="c.unread" class="badge">{{ c.unread }}</span>
        </div>
      </template>
    </div>

    <!-- 聊天室 -->
    <div v-else class="room">
      <div class="room-hd">
        <button class="back" @click="back">‹ 返回</button>
        <b>{{ peerName }}</b>
        <span class="ai-tag" v-if="isAI">AI</span>
      </div>
      <div ref="listEl" class="msgs">
        <div v-if="!messages.length" class="empty">发条消息开始聊天吧{{ isAI ? '，AI 助手随时为你解答' : '' }}</div>
        <div v-for="m in messages" :key="m.id" class="msg" :class="{ mine: m.from_me }">
          <div v-if="m.msg_type === 'text' || m.msg_type === 'ai'" class="bubble" :class="{ ai: m.msg_type === 'ai' }">{{ m.content }}</div>
          <div v-else-if="m.msg_type === 'image'" class="bubble media"><img :src="mediaUrl(m.file_url)" @click="mediaUrl(m.file_url)" /></div>
          <div v-else-if="m.msg_type === 'video'" class="bubble media"><video :src="mediaUrl(m.file_url)" controls playsinline /></div>
          <div v-else-if="m.msg_type === 'file'" class="bubble file">
            <a :href="mediaUrl(m.file_url)" :download="m.file_name" target="_blank">📎 {{ m.file_name || '下载文件' }}</a>
          </div>
          <span class="time">{{ m.time }}</span>
        </div>
      </div>
      <div class="composer">
        <div class="tools">
          <button title="相册选图" :disabled="sending" @click="imgInput.click()">🖼️</button>
          <button title="相册选视频" :disabled="sending" @click="videoInput.click()">🎬</button>
          <button title="上传文件" :disabled="sending" @click="fileInput.click()">📎</button>
        </div>
        <div class="input-row">
          <input v-model="text" placeholder="输入消息…" @keyup.enter="sendText" />
          <button class="send" :disabled="sending || !text.trim()" @click="sendText">发送</button>
        </div>
      </div>
      <input ref="imgInput" type="file" accept="image/*" class="hide" @change="sendFile('image', $event)" />
      <input ref="videoInput" type="file" accept="video/*" class="hide" @change="sendFile('video', $event)" />
      <input ref="fileInput" type="file" class="hide" @change="sendFile('file', $event)" />
    </div>

    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.chat { min-height: 100vh; background: #f3f5f9; padding-bottom: 60px; }
.wrap { max-width: 560px; margin: 0 auto; }
.hd { background: linear-gradient(135deg,#1e5fbf,#0e3f8c); color: #fff; padding: 24px 18px 20px; }
.hd h1 { margin: 0; font-size: 22px; }
.hd p { margin: 6px 0 0; font-size: 13px; opacity: .85; }
.search-bar { padding: 10px 12px; background: #fff; border-bottom: 1px solid #eef0f4; }
.search-bar input { width: 100%; box-sizing: border-box; height: 38px; border: 1px solid #dfe3ea; border-radius: 19px; padding: 0 16px; font-size: 14px; outline: none; background: #f7f9fc; }
.search-bar input:focus { border-color: #1677ff; background: #fff; }
.search-tip { padding: 10px 16px 2px; font-size: 12px; color: #8b95a1; }
.conv { display: flex; align-items: center; gap: 12px; padding: 14px 16px; background: #fff; border-bottom: 1px solid #eef0f4; cursor: pointer; }
.conv:active { background: #f7f9fc; }
.avatar { width: 44px; height: 44px; border-radius: 50%; background: #dbeafe; color: #0e3f8c; display: flex; align-items: center; justify-content: center; font-weight: bold; font-size: 18px; flex-shrink: 0; }
.avatar.ai { background: #ede9fe; }
.conv-main { flex: 1; min-width: 0; }
.conv-top { display: flex; justify-content: space-between; font-size: 15px; }
.conv-top span { color: #9aa5b1; font-size: 12px; }
.conv-last { color: #8b95a1; font-size: 13px; margin-top: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.badge { background: #f5222d; color: #fff; font-size: 11px; border-radius: 10px; padding: 1px 7px; }
.empty { text-align: center; color: #9aa5b1; padding: 40px 20px; font-size: 14px; }
.room { display: flex; flex-direction: column; height: 100vh; padding-bottom: 60px; }
.room-hd { display: flex; align-items: center; gap: 10px; padding: 12px 14px; background: #0e3f8c; color: #fff; }
.room-hd .back { background: none; border: none; color: #fff; font-size: 16px; padding: 0; }
.ai-tag { background: #7c3aed; font-size: 11px; padding: 1px 6px; border-radius: 4px; }
.msgs { flex: 1; overflow-y: auto; padding: 14px; }
.msg { display: flex; flex-direction: column; align-items: flex-start; margin-bottom: 14px; }
.msg.mine { align-items: flex-end; }
.bubble { max-width: 78%; background: #fff; padding: 10px 13px; border-radius: 12px 12px 12px 2px; font-size: 14px; line-height: 1.6; white-space: pre-wrap; word-break: break-word; box-shadow: 0 1px 3px rgba(0,0,0,.06); }
.mine .bubble { background: #dbeafe; border-radius: 12px 12px 2px 12px; }
.bubble.ai { background: #ede9fe; }
.bubble.media { padding: 6px; }
.bubble.media img, .bubble.media video { max-width: 100%; max-height: 320px; border-radius: 8px; display: block; }
.bubble.file a { color: #0e3f8c; text-decoration: none; }
.time { font-size: 11px; color: #aab2bd; margin-top: 4px; }
.composer { border-top: 1px solid #e5e9f0; background: #fff; padding: 8px 10px; }
.tools { display: flex; gap: 16px; margin-bottom: 8px; }
.tools button { background: none; border: none; font-size: 22px; cursor: pointer; }
.input-row { display: flex; gap: 8px; }
.input-row input { flex: 1; border: 1px solid #dfe3ea; border-radius: 20px; padding: 9px 14px; font-size: 14px; outline: none; }
.send { background: #1677ff; color: #fff; border: none; border-radius: 20px; padding: 0 18px; font-size: 14px; }
.send:disabled { opacity: .5; }
.hide { display: none; }
.toast { position: fixed; left: 50%; bottom: 90px; transform: translateX(-50%); background: rgba(0,0,0,.8); color: #fff; padding: 8px 16px; border-radius: 20px; font-size: 13px; z-index: 99; }
</style>
