<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api'

const router = useRouter()
const user = ref(JSON.parse(localStorage.getItem('app_user') || '{}'))
const profile = ref({})

const showProfile = ref(false)
const nick = ref('')
const bindModal = ref(false)
const bindKind = ref('phone')     // phone / wechat / qq
const bindPhone = ref('')
const bindCode = ref('')
const bindNick = ref('')
const bindSent = ref('')
const bindBusy = ref(false)
const avatarInput = ref(null)
const toast = ref('')
const showQr = ref(false)
const qrUrl = ref('')

// —— 个人相册 ——
const album = ref([])
const albumInput = ref(null)
const uploading = ref(false)
const showPrivacy = ref(false)
const privacyPhoto = ref(null)
const privacyUsers = ref([])     // 联系人 + 隐藏状态

async function loadAlbum() {
  const uid = profile.value.id ?? user.value.id
  if (!uid) return
  try { album.value = await api.get(`/mobile/album/${uid}`) }
  catch (e) { /* 静默 */ }
}

function pickAlbum() { albumInput.value.click() }

async function onAlbumChange(e) {
  const f = e.target.files?.[0]
  e.target.value = ''
  if (!f) return
  uploading.value = true
  toastMsg('正在上传…')
  try {
    const fd = new FormData()
    fd.append('file', f)
    await api.post('/mobile/album/upload', fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 60000 })
    toastMsg('已上传到相册')
    loadAlbum()
  } catch (err) { toastMsg(err.message) } finally { uploading.value = false }
}

// 隐私设置：对哪些用户隐藏这张照片/视频
async function openPrivacy(p) {
  privacyPhoto.value = p
  try {
    const contacts = await api.get('/mobile/chat/contacts')
    privacyUsers.value = contacts.filter(c => !c.is_ai).map(c => ({ ...c, hidden: (p.hidden_to || []).includes(c.id) }))
  } catch (e) { privacyUsers.value = [] }
  showPrivacy.value = true
}

async function toggleHide(u) {
  u.hidden = !u.hidden
  try {
    await api.post(`/mobile/album/hide/${privacyPhoto.value.id}`, { target_id: u.id })
    toastMsg(u.hidden ? `已对 ${u.display_name} 隐藏` : `已恢复 ${u.display_name} 可见`)
  } catch (e) { toastMsg(e.message); u.hidden = !u.hidden }
}

async function removePhoto(p) {
  if (!confirm('删除这条内容？')) return
  try {
    await api.delete(`/mobile/album/${p.id}`)
    showPrivacy.value = false
    toastMsg('已删除')
    loadAlbum()
  } catch (e) { toastMsg(e.message) }
}

async function openQr() {
  showQr.value = true
  if (qrUrl.value) return
  try {
    const blob = await api.get('/mobile/chat/qrcode', { responseType: 'blob' })
    qrUrl.value = URL.createObjectURL(blob)
  } catch (e) { toastMsg(e.message); showQr.value = false }
}

const points = ref(0)
const noticeUnread = ref(0)
async function load() {
  try { profile.value = await api.get('/mobile/profile'); loadAlbum() } catch { /* 401 已拦截 */ }
  try { points.value = (await api.get('/points')).balance ?? 0 } catch { /* 静默 */ }
  try { noticeUnread.value = (await api.get('/notifications')).unread ?? 0 } catch { /* 静默 */ }
}
onMounted(load)

function editProfile() {
  nick.value = profile.value.display_name || ''
  showProfile.value = true
}

async function saveProfile() {
  try {
    await api.post('/mobile/profile', { display_name: nick.value })
    toastMsg('昵称已保存')
    showProfile.value = false
    load()
  } catch (e) { toastMsg(e.message) }
}

function pickAvatar() { avatarInput.value.click() }

function onAvatarChange(e) {
  const file = e.target.files[0]
  if (!file) return
  // 前端压缩到 256px 再上传，避免 base64 过大
  const img = new Image()
  img.onload = () => {
    const canvas = document.createElement('canvas')
    const s = Math.min(1, 256 / Math.max(img.width, img.height))
    canvas.width = Math.round(img.width * s)
    canvas.height = Math.round(img.height * s)
    canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height)
    const avatar = canvas.toDataURL('image/jpeg', 0.8)
    api.post('/mobile/profile', { avatar })
      .then(() => { toastMsg('头像已更新'); load() })
      .catch((err) => toastMsg(err.message))
  }
  img.src = URL.createObjectURL(file)
  e.target.value = ''
}

function openBind(kind) {
  bindKind.value = kind
  bindPhone.value = ''
  bindCode.value = ''
  bindNick.value = ''
  bindSent.value = ''
  bindModal.value = true
}

async function sendCode() {
  bindBusy.value = true
  try {
    const data = await api.post('/auth/sms/send', { phone: bindPhone.value })
    bindSent.value = data.demo_code
      ? `演示环境验证码：${data.demo_code}`
      : (data.message || '验证码已发送到手机')
  } catch (e) { toastMsg(e.message) } finally { bindBusy.value = false }
}

async function submitBind() {
  bindBusy.value = true
  try {
    if (bindKind.value === 'phone') {
      await api.post('/mobile/bind/phone', { phone: bindPhone.value, code: bindCode.value })
    } else {
      await api.post('/mobile/bind/social', { kind: bindKind.value, nickname: bindNick.value })
    }
    bindModal.value = false
    toastMsg('绑定成功')
    load()
  } catch (e) { toastMsg(e.message) } finally { bindBusy.value = false }
}

function logout() {
  localStorage.removeItem('app_token')
  localStorage.removeItem('app_user')
  router.replace('/login')
}

function toastMsg(msg) {
  toast.value = msg
  setTimeout(() => toast.value = '', 2400)
}
</script>

<template>
  <div class="page">
    <div class="hero">
      <img v-if="profile.avatar" class="avatar" :src="profile.avatar" @click="pickAvatar" />
      <div v-else class="avatar avatar-txt" @click="pickAvatar">{{ (profile.display_name || user.username || '?')[0] }}</div>
      <input ref="avatarInput" type="file" accept="image/*" style="display:none" @change="onAvatarChange" />
      <h1>{{ profile.display_name || user.username }}<span class="edit-nick" @click="editProfile">✎</span></h1>
      <p>点击头像可更换 · 注册于 {{ profile.created_at || '' }}</p>
    </div>

    <div class="card group">
      <div class="row" @click="openBind('phone')">
        <span>📱</span><b>绑定手机号</b>
        <span class="arrow">{{ profile.bound_phone || '未绑定' }} ›</span>
      </div>
      <div class="row" @click="openBind('wechat')">
        <span>💚</span><b>绑定微信</b>
        <span class="arrow">{{ profile.bound_wechat || '未绑定' }} ›</span>
      </div>
      <div class="row" @click="openBind('qq')">
        <span>💙</span><b>绑定 QQ</b>
        <span class="arrow">{{ profile.bound_qq || '未绑定' }} ›</span>
      </div>
    </div>

    <div class="card row" @click="openQr">
      <span>🪪</span><b>我的二维码</b>
      <span class="arrow">扫码加我聊天 ›</span>
    </div>

    <div class="card row" @click="router.push('/notifications')"><span>🔔</span><b>消息通知</b><span class="arrow">{{ noticeUnread ? noticeUnread + ' 条未读 ›' : '查看通知 ›' }}</span></div>
    <div class="card row" @click="router.push('/points')"><span>🎁</span><b>我的积分</b><span class="arrow">{{ points }} 分 ›</span></div>
    <div class="card group">
      <div class="row" @click="router.push('/my-orders')"><span>📦</span><b>我的快递</b><span class="arrow">›</span></div>
      <div class="row" @click="router.push('/branches')"><span>🏪</span><b>附近网点 / 寄件</b><span class="arrow">›</span></div>
      <div class="row" @click="router.push('/mall')"><span>🛍️</span><b>商城购物</b><span class="arrow">›</span></div>
      <div class="row" @click="router.push('/cart')"><span>🛒</span><b>购物车</b><span class="arrow">›</span></div>
      <div class="row" @click="router.push('/address-book')"><span>📒</span><b>收货地址簿</b><span class="arrow">多地址 / 默认地址 ›</span></div>
      <div class="row" @click="router.push('/after-sale')"><span>↩️</span><b>售后 / 退款</b><span class="arrow">退货退款 / 换货 ›</span></div>
      <div class="row" @click="router.push('/location')"><span>📍</span><b>定位系统</b><span class="arrow">地址坐标 / 地图选点 / 定位 / 转换 ›</span></div>
    </div>

    <div class="sec-head"><b>📷 个人相册</b><span class="muted" @click="pickAlbum" style="cursor:pointer">{{ uploading ? '上传中…' : '＋ 上传照片/视频' }}</span></div>
    <div class="card">
      <input ref="albumInput" type="file" accept="image/*,video/*" style="display:none" @change="onAlbumChange" />
      <div v-if="!album.length" class="album-empty">还没有内容，点右上角「＋ 上传」分享你的生活照片或视频<br/><span class="muted">其他用户访问你的主页时可以看到（可设置对谁隐藏）</span></div>
      <div v-else class="album-grid">
        <div v-for="p in album" :key="p.id" class="album-item" @click="openPrivacy(p)">
          <img v-if="p.media_type === 'image'" :src="p.url" />
          <video v-else :src="p.url" muted playsinline preload="metadata"></video>
          <span v-if="p.media_type === 'video'" class="play-tag">▶</span>
          <span v-if="(p.hidden_to || []).length" class="lock-tag">🔒{{ p.hidden_to.length }}</span>
        </div>
      </div>
    </div>

    <button class="logout" @click="logout">退出登录</button>

    <!-- 昵称弹窗 -->
    <div v-if="showProfile" class="mask" @click.self="showProfile = false">
      <div class="sheet">
        <h3>修改昵称</h3>
        <input class="inp" v-model="nick" maxlength="20" placeholder="输入新昵称" />
        <button class="m-btn" @click="saveProfile">保存</button>
        <button class="ghost" @click="showProfile = false">取消</button>
      </div>
    </div>

    <!-- 绑定弹窗 -->
    <div v-if="bindModal" class="mask" @click.self="bindModal = false">
      <div class="sheet">
        <h3>{{ { phone: '绑定手机号', wechat: '绑定微信', qq: '绑定 QQ' }[bindKind] }}</h3>
        <template v-if="bindKind === 'phone'">
          <input class="inp" v-model="bindPhone" maxlength="11" inputmode="numeric" placeholder="11 位手机号" />
          <div class="code-row">
            <input class="inp" v-model="bindCode" maxlength="6" inputmode="numeric" placeholder="6 位验证码" />
            <button class="send" :disabled="bindBusy || !/^1\d{10}$/.test(bindPhone)" @click="sendCode">获取验证码</button>
          </div>
          <p v-if="bindSent" class="hint">{{ bindSent }}</p>
        </template>
        <template v-else>
          <p class="muted" style="text-align:center;margin:4px 0 10px">演示模式：输入{{ bindKind === 'wechat' ? '微信' : 'QQ' }}昵称完成绑定<br/>接入开放平台后此处为真实扫码授权</p>
          <input class="inp" v-model="bindNick" :placeholder="(bindKind === 'wechat' ? '微信' : 'QQ') + '昵称'" />
        </template>
        <button class="m-btn" :disabled="bindBusy" @click="submitBind">
          {{ bindKind === 'phone' ? '确认绑定' : '完成绑定' }}
        </button>
        <button class="ghost" @click="bindModal = false">取消</button>
      </div>
    </div>

    <!-- 我的二维码弹窗 -->
    <div v-if="showQr" class="mask" @click.self="showQr = false">
      <div class="sheet qr-sheet">
        <h3>我的二维码</h3>
        <img v-if="qrUrl" class="qr-img" :src="qrUrl" alt="我的二维码" />
        <div v-else class="qr-loading">生成中…</div>
        <p class="qr-name">{{ profile.display_name || user.username }}</p>
        <p class="hint">让对方用手机相机「扫一扫」，即可直接打开与你的聊天</p>
        <button class="ghost" @click="showQr = false">关闭</button>
      </div>
    </div>

    <!-- 相册隐私设置弹窗 -->
    <div v-if="showPrivacy && privacyPhoto" class="mask" @click.self="showPrivacy = false">
      <div class="sheet">
        <h3>照片 / 视频设置</h3>
        <img v-if="privacyPhoto.media_type === 'image'" class="pv" :src="privacyPhoto.url" />
        <video v-else class="pv" :src="privacyPhoto.url" controls playsinline></video>
        <p class="hint">🔒 勾选要对其隐藏的用户（对方看不到这条内容），再次点按取消隐藏</p>
        <div class="pusers">
          <button v-for="u in privacyUsers" :key="u.id" class="puser" :class="{ hid: u.hidden }" @click="toggleHide(u)">
            {{ u.hidden ? '🙈' : '👤' }} {{ u.display_name }}
          </button>
          <p v-if="!privacyUsers.length" class="muted" style="text-align:center">暂无其他用户</p>
        </div>
        <button class="m-btn danger" @click="removePhoto(privacyPhoto)">🗑️ 删除这条内容</button>
        <button class="ghost" @click="showPrivacy = false">关闭</button>
      </div>
    </div>

    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.avatar {
  width: 60px; height: 60px; border-radius: 50%;
  object-fit: cover; border: 2px solid rgba(255,255,255,.6);
  margin-bottom: 8px;
}
.avatar-txt {
  background: #fff; color: #2563eb;
  display: flex; align-items: center; justify-content: center;
  font-size: 26px; font-weight: 700;
}
.hero { display: flex; flex-direction: column; align-items: center; text-align: center; }
.hero h1 { display: flex; align-items: center; justify-content: center; gap: 6px; margin: 0; }
.edit-nick { font-size: 14px; color: #93c5fd; cursor: pointer; padding: 2px 4px; }
.hero p { font-size: 12px; opacity: .8; }
.card.group { padding: 4px 14px; }
.card.group .row { padding: 12px 0; }
.card.group .row + .row { border-top: 1px solid #f0f2f6; }
.row { display: flex; align-items: center; gap: 12px; cursor: pointer; }
.row b { flex: 1; font-size: 15px; }
.row .arrow { color: #9ca3af; font-size: 13px; max-width: 45%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sec-head { display: flex; justify-content: space-between; margin: 4px 2px 10px; }
.logout {
  width: 100%; height: 44px; border-radius: 22px;
  background: #fff; color: #dc2626; margin-top: 16px;
  box-shadow: 0 2px 10px rgba(31,41,55,.06);
}
.mask { position: fixed; inset: 0; background: rgba(15,23,42,.55); display: flex; align-items: flex-end; z-index: 50; }
.sheet { width: 100%; max-width: 480px; margin: 0 auto; background: #fff; border-radius: 18px 18px 0 0; padding: 20px 18px calc(20px + env(safe-area-inset-bottom)); }
.sheet h3 { margin-bottom: 12px; text-align: center; }
.inp {
  width: 100%; height: 42px; border: 1px solid #e5e7eb; border-radius: 10px;
  padding: 0 12px; font-size: 15px; margin-bottom: 10px;
}
.code-row { display: flex; gap: 10px; }
.code-row .inp { flex: 1; }
.send { width: 110px; border-radius: 10px; background: #eff6ff; color: #2563eb; font-size: 14px; }
.send:disabled { opacity: .5; }
.hint { color: #16a34a; font-size: 13px; margin-bottom: 8px; text-align: center; }
.muted { font-size: 13px; color: #6b7280; }
.m-btn { width: 100%; height: 44px; border-radius: 22px; background: #2563eb; color: #fff; font-size: 15px; margin-bottom: 10px; }
.m-btn:disabled { opacity: .55; }
.ghost { width: 100%; height: 40px; border-radius: 20px; background: #f3f4f6; color: #6b7280; }
.qr-sheet { text-align: center; }
.qr-img { width: 220px; height: 220px; display: block; margin: 4px auto 12px; border-radius: 12px; border: 1px solid #eef0f4; }
.qr-loading { height: 220px; display: flex; align-items: center; justify-content: center; color: #9ca3af; }
.qr-name { font-size: 16px; font-weight: 700; margin: 0 0 6px; }

/* 个人相册 */
.album-empty { padding: 18px 6px; text-align: center; color: #9aa5b1; font-size: 13px; line-height: 1.9; }
.album-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
.album-item { position: relative; aspect-ratio: 1; border-radius: 8px; overflow: hidden; background: #f1f5f9; cursor: pointer; }
.album-item img, .album-item video { width: 100%; height: 100%; object-fit: cover; display: block; }
.play-tag { position: absolute; right: 4px; bottom: 4px; color: #fff; font-size: 11px; background: rgba(0,0,0,.45); border-radius: 8px; padding: 1px 6px; }
.lock-tag { position: absolute; left: 4px; top: 4px; color: #fff; font-size: 11px; background: rgba(239,68,68,.75); border-radius: 8px; padding: 1px 6px; }
.pv { width: 100%; max-height: 220px; object-fit: cover; border-radius: 10px; display: block; margin-bottom: 10px; background: #f1f5f9; }
.pusers { display: flex; flex-wrap: wrap; gap: 8px; max-height: 130px; overflow-y: auto; margin-bottom: 12px; }
.puser { background: #f3f4f6; border: 1px solid transparent; color: #374151; font-size: 12px; padding: 6px 12px; border-radius: 16px; cursor: pointer; }
.puser.hid { background: #fef2f2; border-color: #f5222d; color: #f5222d; }
.m-btn.danger { background: #ef4444; }
</style>
