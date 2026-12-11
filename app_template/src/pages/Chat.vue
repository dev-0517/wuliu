<script setup>
import { onMounted, onUnmounted, ref, computed, nextTick, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import jsQR from 'jsqr'
import api from '../api'
import SwitchBar from '../components/SwitchBar.vue'

const groupItems = [
  { label: '消息', ico: '💬', path: '/chat' },
  { label: 'AI助手', ico: '✦', path: '/ai' },
]

const route = useRoute()
const router = useRouter()
const me = JSON.parse(localStorage.getItem('app_user') || '{}')
const toast = ref('')
function toastMsg(m) { toast.value = m; setTimeout(() => { if (toast.value === m) toast.value = '' }, 2500) }

const conversations = ref([])
const contacts = ref([])
const searchResults = ref([])
const friendRequests = ref([])
const showRequests = ref(false)
const knownRequestIds = ref([])
const isFriend = ref(true)
const kw = ref('')
const messages = ref([])
const peerId = ref(null)
const peerName = ref('')
const peerAvatar = ref('')
const isAI = ref(false)
const myAvatar = ref('')
const myName = ref('')
const text = ref('')
const sending = ref(false)
const listEl = ref(null)
const imgInput = ref(null)
const videoInput = ref(null)
const fileInput = ref(null)
// 扫一扫（摄像头）
const scanning = ref(false)
const scanErr = ref('')
const videoEl = ref(null)
let scanStream = null
let scanTimer = null
const scanCanvas = typeof document !== 'undefined' ? document.createElement('canvas') : null
let timer = null

async function loadConversations() {
  try { conversations.value = await api.get('/mobile/chat/conversations') }
  catch (e) { toastMsg(e.message) }
}

async function loadContacts() {
  try { contacts.value = await api.get('/mobile/chat/contacts') }
  catch { /* 静默失败，不影响会话列表 */ }
}

async function loadMyProfile() {
  try {
    const p = await api.get('/mobile/profile')
    myAvatar.value = p.avatar || ''
    myName.value = p.display_name || me.username || '我'
  } catch { /* 401 已全局拦截 */ }
}

// 搜索：按昵称或手机号过滤（空关键词时展示全部会话）
const filteredConvs = computed(() => {
  const k = kw.value.trim().toLowerCase()
  if (!k) return conversations.value
  return conversations.value.filter(c => (c.display_name || '').toLowerCase().includes(k))
})
const matchedUsers = computed(() => searchResults.value)

watch(kw, async (v) => {
  const k = v.trim()
  if (!k) { searchResults.value = []; return }
  try { searchResults.value = await api.get(`/mobile/chat/search?q=${encodeURIComponent(k)}`) }
  catch { searchResults.value = [] }
})

async function openChat(peer) {
  peerId.value = peer.id
  peerName.value = peer.display_name
  peerAvatar.value = peer.avatar || ''
  isAI.value = !!peer.is_ai
  isFriend.value = !!peer.is_ai || peer.relation === 'friend' || contacts.value.some(c => c.id === peer.id)
  await loadMessages()
  router.replace(`/chat/${peer.id}`)
}

async function requestFriend(peer) {
  try {
    const r = await api.post(`/mobile/chat/friend/request/${peer.id}`, {})
    toastMsg(r.message)
    peer.relation = r.status
    searchResults.value = [...searchResults.value]
    if (r.status === 'friend') {
      contacts.value = await api.get('/mobile/chat/contacts')
      isFriend.value = true
    }
  } catch (e) { toastMsg(e.message) }
}

async function loadFriendRequests() {
  try {
    const rows = await api.get('/mobile/chat/friend/requests')
    const fresh = rows.filter(r => !knownRequestIds.value.includes(r.id))
    friendRequests.value = rows
    if (fresh.length) showRequests.value = true
    knownRequestIds.value = rows.map(r => r.id)
  } catch { /* 静默 */ }
}

async function handleRequest(r, accept) {
  try {
    const res = await api.post(`/mobile/chat/friend/handle/${r.id}`, { accept })
    toastMsg(res.message)
    friendRequests.value = friendRequests.value.filter(x => x.id !== r.id)
    knownRequestIds.value = knownRequestIds.value.filter(x => x !== r.id)
    contacts.value = await api.get('/mobile/chat/contacts')
    loadConversations()
  } catch (e) { toastMsg(e.message) }
}

async function deleteFriend() {
  if (!confirm('确认删除该好友？两人之间的聊天记录会全部清空，重新添加后从头开始。')) return
  try {
    const r = await api.post(`/mobile/chat/friend/delete/${card.value.id}`, {})
    toastMsg(r.message)
    showCard.value = false
    back()
  } catch (e) { toastMsg(e.message) }
}

async function loadMessages(silent = false) {
  if (peerId.value == null) return
  try {
    const rows = await api.get(`/mobile/chat/messages/${peerId.value}`)
    // 数量 / 已读 / 消息类型（撤回）任一变化都要刷新
    const sig = rows.map(r => `${r.id}:${r.read ? 1 : 0}:${r.msg_type}`).join('|')
    const oldSig = messages.value.map(r => `${r.id}:${r.read ? 1 : 0}:${r.msg_type}`).join('|')
    if (rows.length !== messages.value.length || sig !== oldSig || !silent) {
      const grew = rows.length > messages.value.length
      messages.value = rows
      if (grew || !silent) scrollBottom()
    }
  } catch (e) { if (!silent) toastMsg(e.message) }
}

// 对方资料卡（隐私脱敏）
const showCard = ref(false)
const card = ref(null)
const cardAlbum = ref([])
async function openCard() {
  if (isAI.value) { toastMsg('AI 助手没有个人资料'); return }
  try {
    card.value = await api.get(`/mobile/chat/user-card/${peerId.value}`)
    cardAlbum.value = await api.get(`/mobile/album/${peerId.value}`)
    showCard.value = true
  } catch (e) { toastMsg(e.message) }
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
  // 按扩展名自动纠正类型：任何一个按钮都可以传图片/视频/文件
  kind = detectKind(f.name)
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

function back() { peerId.value = null; peerAvatar.value = ''; router.replace('/chat'); loadConversations(); loadContacts() }

function mediaUrl(u) { return u.startsWith('http') ? u : u }

const IMG_EXTS = ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'heic', 'heif']
const VID_EXTS = ['mp4', 'mov', 'm4v', 'webm']
function detectKind(name) {
  const ext = (name.split('.').pop() || '').toLowerCase()
  if (IMG_EXTS.includes(ext)) return 'image'
  if (VID_EXTS.includes(ext)) return 'video'
  return 'file'
}

// 撤回（自己发的、2 分钟内）/ 删除（不想看的消息，仅自己不可见）：双击确认
const pendingRecall = ref(null)
let recallTimer = null
function recallMsg(m) {
  if (pendingRecall.value !== m.id) {
    pendingRecall.value = m.id
    clearTimeout(recallTimer)
    recallTimer = setTimeout(() => { pendingRecall.value = null }, 3000)
    return
  }
  pendingRecall.value = null
  clearTimeout(recallTimer)
  const canRecall = m.from_me && !isAI.value && !m.expired  // 只有自己发的、未超时、非 AI 会话才能撤回
  const url = canRecall ? `/mobile/chat/recall/${m.id}` : `/mobile/chat/delete/${m.id}`
  api.post(url)
    .then(() => loadMessages())
    .catch(e => toastMsg(e.message))
}

function btnLabel(m) {
  const canRecall = m.from_me && !isAI.value && !m.expired
  if (pendingRecall.value === m.id) return canRecall ? '再点一次确认撤回' : '再点一次确认删除'
  return canRecall ? '撤回' : '删除'
}

// —— 扫一扫：打开后置摄像头，逐帧解码二维码 ——
async function openScanner() {
  scanErr.value = ''
  if (!navigator.mediaDevices?.getUserMedia) {
    scanErr.value = '当前页面不是 HTTPS，浏览器禁止使用摄像头。请用 https:// 地址访问后再试，或使用系统相机「扫一扫」扫描对方二维码。'
    scanning.value = true
    return
  }
  scanning.value = true
  try {
    scanStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } })
    await nextTick()
    if (videoEl.value) {
      videoEl.value.srcObject = scanStream
      videoEl.value.play().catch(() => {})
    }
    scanTimer = setInterval(tickScan, 250)
  } catch (e) {
    scanErr.value = '无法打开摄像头：' + (e.message || '权限被拒绝，请检查浏览器授权')
  }
}

function tickScan() {
  const v = videoEl.value
  if (!v || !scanCanvas || v.readyState < 2 || !v.videoWidth) return
  scanCanvas.width = v.videoWidth
  scanCanvas.height = v.videoHeight
  const ctx = scanCanvas.getContext('2d')
  ctx.drawImage(v, 0, 0)
  const frame = ctx.getImageData(0, 0, scanCanvas.width, scanCanvas.height)
  const code = jsQR(frame.data, frame.width, frame.height)
  if (code && code.data) handleScan(code.data)
}

function handleScan(raw) {
  const m = raw.match(/chat\/(\d+)/)
  const uid = m ? Number(m[1]) : (/^\d+$/.test(raw.trim()) ? Number(raw.trim()) : null)
  closeScanner()
  if (uid == null) { toastMsg('二维码不是本平台的用户码'); return }
  if (uid === me.id) { toastMsg('这是你自己的二维码'); return }
  const found = contacts.value.find(c => c.id === uid)
  openChat(found || { id: uid, display_name: `用户${uid}`, is_ai: uid === 0 })
}

function closeScanner() {
  scanning.value = false
  scanErr.value = ''
  if (scanTimer) { clearInterval(scanTimer); scanTimer = null }
  if (scanStream) { scanStream.getTracks().forEach(t => t.stop()); scanStream = null }
}

onMounted(async () => {
  loadMyProfile()
  await loadConversations()
  await loadContacts()
  await loadFriendRequests()
  const pid = route.params.peerId
  if (pid != null) {
    // 从会话/联系人里补全头像与昵称（扫码或直接输入链接进入时）
    const conv = conversations.value.find(c => String(c.id) === String(pid))
    const c = contacts.value.find(x => String(x.id) === String(pid))
    const peer = conv ? { ...conv, avatar: c?.avatar || '' } : (c || { id: Number(pid), display_name: `用户${pid}`, is_ai: Number(pid) === 0 })
    await openChat(peer)
  }
  timer = setInterval(() => {
    if (peerId.value != null) loadMessages(true)
    else { loadConversations(); loadFriendRequests() }
  }, 4000)
})
onUnmounted(() => { clearInterval(timer); closeScanner() })
</script>

<template>
  <div class="chat">
    <!-- 会话列表 -->
    <div v-if="peerId == null" class="wrap">
      <div class="hd">
        <div class="hd-row">
          <div>
            <h1>消息</h1>
            <p>与好友聊天 · 文件互传 · AI 智能问答</p>
          </div>
          <button class="scan-entry" @click="openScanner">▣ 扫一扫</button>
        </div>
        <SwitchBar :items="groupItems" active="/chat" />
      </div>
      <div class="search-bar">
        <input v-model="kw" type="search" placeholder="搜索昵称或手机号，添加聊天" />
      </div>
      <!-- 搜索到的用户（昵称/手机号匹配），点击直接开聊 -->
      <template v-if="kw.trim()">
        <div v-if="matchedUsers.length" class="search-tip">找到 {{ matchedUsers.length }} 位用户</div>
        <div v-for="c in matchedUsers" :key="'u' + c.id" class="conv">
          <div class="avatar" :class="{ ai: c.is_ai }" @click="openChat(c)">{{ c.is_ai ? '🤖' : (c.display_name || '用')[0] }}</div>
          <div class="conv-main" @click="openChat(c)">
            <div class="conv-top"><b>{{ c.display_name }}</b></div>
            <div class="conv-last">{{ c.is_ai ? 'AI 智能问答' : (c.phone ? '📱 ' + c.phone : '点击头像查看资料') }}</div>
          </div>
          <button v-if="c.relation === 'none'" class="add-btn" @click="requestFriend(c)">＋ 申请</button>
          <span v-else-if="c.relation === 'outgoing'" class="rel-tip">已申请</span>
          <span v-else-if="c.relation === 'incoming'" class="rel-tip">待你同意</span>
          <span v-else-if="c.relation === 'friend'" class="rel-tip">好友</span>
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
        <button v-else-if="!isFriend" class="room-add" @click="requestFriend({ id: peerId, relation: 'none' })">＋ 申请好友</button>
      </div>
      <div v-if="!isAI && !isFriend" class="friend-tip">你们还不是好友，对方同意后才能聊天</div>
      <div ref="listEl" class="msgs">
        <div v-if="!messages.length" class="empty">发条消息开始聊天吧{{ isAI ? '，AI 助手随时为你解答' : '' }}</div>
        <div v-for="m in messages" :key="m.id" class="msg" :class="{ mine: m.from_me }">
          <!-- 撤回提示：居中灰字 -->
          <div v-if="m.msg_type === 'recall'" class="recall-line">{{ m.from_me ? '你撤回了一条消息' : '对方撤回了一条消息' }}</div>
          <template v-else>
            <div class="msg-row">
              <div v-if="!m.from_me" class="m-ava" :class="{ ai: isAI, click: !isAI }" @click="openCard">
                <img v-if="!isAI && peerAvatar" :src="peerAvatar" />
                <span v-else>{{ isAI ? '🤖' : (peerName || '用')[0] }}</span>
              </div>
              <div v-if="m.msg_type === 'text' || m.msg_type === 'ai'" class="bubble" :class="{ ai: m.msg_type === 'ai' }">{{ m.content }}</div>
              <div v-else-if="m.msg_type === 'image'" class="bubble media"><img :src="mediaUrl(m.file_url)" @click="mediaUrl(m.file_url)" /></div>
              <div v-else-if="m.msg_type === 'video'" class="bubble media"><video :src="mediaUrl(m.file_url)" controls playsinline /></div>
              <div v-else-if="m.msg_type === 'file'" class="bubble file">
                <a :href="mediaUrl(m.file_url)" :download="m.file_name" target="_blank">📎 {{ m.file_name || '下载文件' }}</a>
              </div>
              <div v-if="m.from_me" class="m-ava">
                <img v-if="myAvatar" :src="myAvatar" />
                <span v-else>{{ (myName || '我')[0] }}</span>
              </div>
            </div>
            <span class="time">
              {{ m.time }}<template v-if="m.from_me && !isAI"> · <b :class="m.read ? 'read' : 'unread'">{{ m.read ? '已读' : '未读' }}</b></template>
              <button v-if="['text','image','video','file'].includes(m.msg_type)" class="recall-btn" :class="{ danger: pendingRecall === m.id }" @click="recallMsg(m)">{{ btnLabel(m) }}</button>
            </span>
          </template>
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

    <!-- 对方资料卡（隐私脱敏） -->
    <div v-if="showCard && card" class="mask" @click.self="showCard = false">
      <div class="sheet">
        <div class="card-head">
          <img v-if="card.avatar" class="card-ava" :src="card.avatar" />
          <div v-else class="card-ava">{{ (card.display_name || '用')[0] }}</div>
          <b class="card-name">{{ card.display_name }}</b>
          <span class="card-since">注册于 {{ card.member_since }}</span>
        </div>
        <div class="card-row"><span>📱 手机号</span><b>{{ card.phone_masked || '未绑定' }}</b><i>🔒 隐私</i></div>
        <div class="card-row"><span>💚 微信</span><b>{{ card.has_wechat ? '已绑定' : '未绑定' }}</b><i>🔒 昵称不可见</i></div>
        <div class="card-row"><span>💙 QQ</span><b>{{ card.has_qq ? '已绑定' : '未绑定' }}</b><i>🔒 昵称不可见</i></div>
        <div class="card-album-sec">
          <b>📷 TA 的相册</b>
          <div v-if="cardAlbum.length" class="card-album">
            <img v-for="p in cardAlbum.filter(x => x.media_type === 'image')" :key="p.id" :src="p.url" @click="mediaUrl(p.url)" />
            <video v-for="p in cardAlbum.filter(x => x.media_type === 'video')" :key="'v'+p.id" :src="p.url" muted playsinline preload="metadata"></video>
          </div>
          <p v-else class="card-note" style="margin:6px 0 0">TA 还没有公开照片</p>
        </div>
        <p class="card-note">🔒 登录账号、完整手机号、社交昵称为对方隐私信息，仅展示脱敏结果</p>
        <button v-if="card.is_friend" class="card-delete" @click="deleteFriend">删除好友</button>
        <button class="card-close" @click="showCard = false">关闭</button>
      </div>
    </div>

    <!-- 新好友申请弹窗 -->
    <div v-if="showRequests && friendRequests.length" class="mask" @click.self="showRequests = false">
      <div class="sheet">
        <h3>🔔 新的好友申请</h3>
        <div v-for="r in friendRequests" :key="r.id" class="card-row">
          <div class="avatar">{{ (r.display_name || '用')[0] }}</div>
          <div class="conv-main">
            <b>{{ r.display_name }}</b>
            <div class="conv-last">{{ r.note || '申请添加你为好友' }} · {{ r.created_at }}</div>
          </div>
          <button class="req-ok" @click="handleRequest(r, true)">同意</button>
          <button class="req-no" @click="handleRequest(r, false)">拒绝</button>
        </div>
        <button class="card-close" @click="showRequests = false">稍后处理</button>
      </div>
    </div>

    <div v-if="toast" class="toast">{{ toast }}</div>

    <!-- 扫一扫（摄像头） -->
    <div v-if="scanning" class="scan-mask">
      <button class="scan-close" @click="closeScanner">✕ 关闭</button>
      <video v-if="!scanErr" ref="videoEl" class="scan-video" playsinline muted autoplay></video>
      <div v-if="!scanErr" class="scan-box"></div>
      <div v-if="scanErr" class="scan-msg">{{ scanErr }}</div>
      <div v-else class="scan-hint">对准对方的「我的二维码」，自动识别并打开聊天</div>
    </div>
  </div>
</template>

<style scoped>
.chat { min-height: 100vh; background: #f3f5f9; padding-bottom: 60px; }
.wrap { max-width: 480px; margin: 0 auto; }
.hd { background: linear-gradient(135deg,#1e5fbf,#0e3f8c); color: #fff; padding: 24px 18px 20px; }
.hd h1 { margin: 0; font-size: 22px; }
.hd p { margin: 6px 0 0; font-size: 13px; opacity: .85; }
.search-bar { padding: 10px 12px; background: #fff; border-bottom: 1px solid #eef0f4; }
.search-bar input { width: 100%; box-sizing: border-box; height: 38px; border: 1px solid #dfe3ea; border-radius: 19px; padding: 0 16px; font-size: 14px; outline: none; background: #f7f9fc; }
.search-bar input:focus { border-color: #1677ff; background: #fff; }
.search-tip { padding: 10px 16px 2px; font-size: 12px; color: #8b95a1; }
.hd-row { display: flex; align-items: center; justify-content: space-between; }
.scan-entry { background: rgba(255,255,255,.18); color: #fff; border: 1px solid rgba(255,255,255,.45); border-radius: 18px; padding: 8px 14px; font-size: 14px; white-space: nowrap; }
.scan-entry:active { background: rgba(255,255,255,.3); }
.conv { display: flex; align-items: center; gap: 12px; padding: 14px 16px; background: #fff; border-bottom: 1px solid #eef0f4; cursor: pointer; }
.conv:active { background: #f7f9fc; }
.avatar { width: 44px; height: 44px; border-radius: 50%; background: #dbeafe; color: #0e3f8c; display: flex; align-items: center; justify-content: center; font-weight: bold; font-size: 18px; flex-shrink: 0; }
.avatar.ai { background: #ede9fe; }
.conv-main { flex: 1; min-width: 0; }
.conv-top { display: flex; justify-content: space-between; font-size: 15px; }
.conv-top span { color: #9aa5b1; font-size: 12px; }
.conv-last { color: #8b95a1; font-size: 13px; margin-top: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.badge { background: #f5222d; color: #fff; font-size: 11px; border-radius: 10px; padding: 1px 7px; }
.add-btn { background: #1677ff; color: #fff; border: none; border-radius: 16px; padding: 6px 12px; font-size: 12px; white-space: nowrap; }
.rel-tip { color: #8b95a1; font-size: 12px; white-space: nowrap; }
.room-add { margin-left: auto; background: rgba(255,255,255,.18); color: #fff; border: 1px solid rgba(255,255,255,.5); border-radius: 16px; padding: 5px 12px; font-size: 12px; }
.friend-tip { background: #fff7e6; color: #ad6800; font-size: 12px; padding: 8px 14px; text-align: center; }
.card-delete { width: 100%; height: 40px; border-radius: 20px; background: #fef2f2; color: #dc2626; margin-bottom: 10px; }
.req-ok { background: #1677ff; color: #fff; border: none; border-radius: 14px; padding: 5px 12px; font-size: 12px; }
.req-no { background: #f3f4f6; color: #6b7280; border: none; border-radius: 14px; padding: 5px 12px; font-size: 12px; }
.sheet h3 { margin: 0 0 8px; font-size: 16px; }
.empty { text-align: center; color: #9aa5b1; padding: 40px 20px; font-size: 14px; }
.room { display: flex; flex-direction: column; max-width: 480px; margin: 0 auto; height: 100vh; padding-bottom: 60px; background: #f3f5f9; }
.room-hd { display: flex; align-items: center; gap: 10px; padding: 12px 14px; background: #0e3f8c; color: #fff; }
.room-hd .back { background: none; border: none; color: #fff; font-size: 16px; padding: 0; }
.ai-tag { background: #7c3aed; font-size: 11px; padding: 1px 6px; border-radius: 4px; }
.msgs { flex: 1; overflow-y: auto; padding: 14px; }
.msg { display: flex; flex-direction: column; align-items: flex-start; margin-bottom: 14px; }
.msg.mine { align-items: flex-end; }
.msg-row { display: flex; align-items: flex-start; gap: 8px; width: 100%; }
.msg.mine .msg-row { justify-content: flex-end; }
.m-ava { width: 34px; height: 34px; border-radius: 50%; overflow: hidden; flex-shrink: 0; background: #dbeafe; color: #0e3f8c; display: flex; align-items: center; justify-content: center; font-size: 15px; font-weight: bold; }
.m-ava.ai { background: #ede9fe; }
.m-ava.click { cursor: pointer; }
.m-ava.click:active { transform: scale(.92); }
.time b.read { color: #1677ff; font-weight: normal; }
.time b.unread { color: #aab2bd; font-weight: normal; }
.recall-btn { background: none; border: none; color: #8b95a1; font-size: 11px; padding: 0; margin-left: 6px; text-decoration: underline; cursor: pointer; }
.recall-btn.danger { color: #f5222d; font-weight: bold; }
.recall-btn:active { color: #f5222d; }
.recall-line { align-self: center; color: #9aa5b1; font-size: 12px; background: rgba(0,0,0,.04); border-radius: 10px; padding: 4px 12px; margin: 0 auto 14px; }
.mask { position: fixed; inset: 0; background: rgba(15,23,42,.55); display: flex; align-items: flex-end; z-index: 100; }
.sheet { width: 100%; max-width: 480px; margin: 0 auto; background: #fff; border-radius: 18px 18px 0 0; padding: 20px 18px calc(20px + env(safe-area-inset-bottom)); }
.card-head { display: flex; flex-direction: column; align-items: center; gap: 6px; margin-bottom: 14px; }
.card-ava { width: 64px; height: 64px; border-radius: 50%; object-fit: cover; background: #dbeafe; color: #0e3f8c; display: flex; align-items: center; justify-content: center; font-size: 26px; font-weight: bold; }
.card-name { font-size: 17px; }
.card-since { color: #8b95a1; font-size: 12px; }
.card-row { display: flex; align-items: center; gap: 10px; padding: 12px 4px; border-bottom: 1px solid #f0f2f6; font-size: 14px; }
.card-row span { width: 80px; color: #6b7280; }
.card-row b { flex: 1; }
.card-row i { font-style: normal; color: #c0c6cf; font-size: 12px; }
.card-note { color: #9aa5b1; font-size: 12px; line-height: 1.7; margin: 12px 0; }
.card-album-sec { margin-top: 12px; }
.card-album-sec > b { font-size: 13px; color: #1f2937; }
.card-album { display: grid; grid-template-columns: repeat(3, 1fr); gap: 5px; margin-top: 8px; }
.card-album img, .card-album video { width: 100%; aspect-ratio: 1; object-fit: cover; border-radius: 6px; background: #f1f5f9; cursor: pointer; }
.card-close { width: 100%; height: 40px; border-radius: 20px; background: #f3f4f6; color: #6b7280; }
.m-ava img { width: 100%; height: 100%; object-fit: cover; }
.bubble { max-width: 72%; background: #fff; padding: 10px 13px; border-radius: 12px 12px 12px 2px; font-size: 14px; line-height: 1.6; white-space: pre-wrap; word-break: break-word; box-shadow: 0 1px 3px rgba(0,0,0,.06); }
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
.scan-mask { position: fixed; inset: 0; background: #000; z-index: 200; display: flex; align-items: center; justify-content: center; }
.scan-video { width: 100%; height: 100%; object-fit: cover; }
.scan-box { position: absolute; left: 50%; top: 50%; width: 240px; height: 240px; transform: translate(-50%, -50%); border: 2px solid #fff; border-radius: 12px; box-shadow: 0 0 0 2000px rgba(0,0,0,.35); }
.scan-close { position: absolute; top: calc(16px + env(safe-area-inset-top)); left: 16px; background: rgba(255,255,255,.15); color: #fff; border: none; border-radius: 18px; padding: 8px 14px; font-size: 14px; z-index: 2; }
.scan-hint { position: absolute; bottom: calc(40px + env(safe-area-inset-bottom)); left: 0; right: 0; text-align: center; color: #fff; font-size: 14px; }
.scan-msg { color: #fff; padding: 0 24px; text-align: center; font-size: 14px; line-height: 1.8; }
</style>
