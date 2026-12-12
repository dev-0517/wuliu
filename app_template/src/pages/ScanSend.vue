<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import jsQR from 'jsqr'
import api from '../api'
import { geocode } from '../amap'
import { readLoc } from '../geo'
import { getCommon, saveCommon } from '../commonInfo'

const route = useRoute()
const router = useRouter()
const tab = ref('scan')
const state = ref('idle')   // idle | ready | sending | success | error
const msg = ref('')
const form = ref({ receiver_name: '', receiver_phone: '', receiver_address: '', goods: '个人寄件', weight_kg: 1 })
const order = ref(null)
const manual = ref('')
const hasCommon = ref(false)

function fillCommon() {
  getCommon('send').then(c => {
    if (!c) { toast('还没有常用寄件信息，请先在网点寄件页填写一次'); return }
    form.value = {
      receiver_name: c.receiver_name || '', receiver_phone: c.receiver_phone || '',
      receiver_address: c.receiver_address || '', goods: c.goods || '个人寄件',
      weight_kg: c.weight_kg || 1,
    }
    state.value = 'ready'
    toast('已填入常用寄件信息')
  })
}

const scanning = ref(false)
const scanErr = ref('')
const videoEl = ref(null)
let scanStream = null
let scanTimer = null
const scanCanvas = typeof document !== 'undefined' ? document.createElement('canvas') : null

const genForm = ref({ receiver_name: '', receiver_phone: '', receiver_address: '', goods: '个人寄件', weight_kg: 1 })
const genUrl = ref('')
const genBusy = ref(false)

function toast(m) { msg.value = m; if (m) setTimeout(() => { if (msg.value === m) msg.value = '' }, 3000) }

// ---------- 二维码解析 ----------
function b64decode(s) {
  const pad = '=='.slice(0, (4 - s.length % 4) % 4)
  const bin = atob(s.replace(/-/g, '+').replace(/_/g, '/') + pad)
  return new TextDecoder().decode(Uint8Array.from(bin, c => c.charCodeAt(0)))
}
function parseQr(raw) {
  const text = String(raw || '').trim()
  if (!text) return null
  // 本平台寄件码：链接中带 d=<base64url JSON>
  try {
    const u = new URL(text)
    const hashQuery = u.hash.includes('?') ? u.hash.slice(u.hash.indexOf('?') + 1) : ''
    const d = u.searchParams.get('d') || new URLSearchParams(hashQuery).get('d')
    if (d) return JSON.parse(b64decode(d))
    if (u.searchParams.get('receiver_phone')) {
      return { receiver_name: u.searchParams.get('receiver_name') || '',
        receiver_phone: u.searchParams.get('receiver_phone'),
        receiver_address: u.searchParams.get('receiver_address') || '',
        goods: u.searchParams.get('goods') || '个人寄件',
        weight_kg: Number(u.searchParams.get('weight_kg') || 1) }
    }
    if (u.hash.includes('scan-confirm')) return { error: '这是管理后台的扫码登录码，不是寄件码。请点「去寄件页」重新生成寄件码。' }
    if (/\/chat\/\d+/.test(u.hash + u.pathname)) return { error: '这是加好友的用户二维码，不是寄件码。' }
  } catch { /* 不是链接，继续按纯文本判断 */ }
  if (text.startsWith('{')) {
    try {
      const o = JSON.parse(text)
      if (o.receiver_phone) return o
    } catch { /* ignore */ }
  }
  return { error: '无法识别该二维码，请使用本平台生成的寄件码，或手动填写收件信息。' }
}

function applyParsed(parsed) {
  if (!parsed) { toast('二维码内容为空'); return }
  if (parsed.error) { state.value = 'error'; toast(parsed.error); return }
  form.value = {
    receiver_name: parsed.receiver_name || '',
    receiver_phone: String(parsed.receiver_phone || ''),
    receiver_address: parsed.receiver_address || '',
    goods: parsed.goods || '个人寄件',
    weight_kg: Number(parsed.weight_kg || 1),
  }
  state.value = 'ready'
  if (!form.value.receiver_name || !form.value.receiver_phone) toast('寄件码信息不完整，请补全后下单')
}

// ---------- 摄像头扫码 ----------
async function openScanner() {
  scanErr.value = ''
  if (!navigator.mediaDevices?.getUserMedia) {
    scanErr.value = '当前环境无法使用摄像头（需 HTTPS 和浏览器授权），请在下方粘贴寄件码内容或手动填写。'
    scanning.value = true
    return
  }
  scanning.value = true
  try {
    scanStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } })
    await new Promise(r => setTimeout(r, 60))
    if (videoEl.value) {
      videoEl.value.srcObject = scanStream
      videoEl.value.play().catch(() => {})
    }
    scanTimer = setInterval(tickScan, 250)
  } catch (e) {
    scanErr.value = '无法打开摄像头：' + (e.message || '权限被拒绝')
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
  if (code?.data) { closeScanner(); applyParsed(parseQr(code.data)) }
}
function closeScanner() {
  scanning.value = false
  scanErr.value = ''
  if (scanTimer) { clearInterval(scanTimer); scanTimer = null }
  if (scanStream) { scanStream.getTracks().forEach(t => t.stop()); scanStream = null }
}
function parseManual() {
  closeScanner()
  applyParsed(parseQr(manual.value))
}

// ---------- 下单 ----------
async function submit() {
  if (!form.value.receiver_name.trim() || !String(form.value.receiver_phone).trim()) {
    toast('请填写收件人姓名和电话'); return
  }
  state.value = 'sending'
  try {
    const loc = readLoc() || {}
    let dest = null
    try { if (form.value.receiver_address.trim().length >= 4) dest = await geocode(form.value.receiver_address.trim()) } catch { /* 定位失败仍可寄件 */ }
    const data = await api.post('/mobile/send', {
      receiver_name: form.value.receiver_name.trim(),
      receiver_phone: String(form.value.receiver_phone).trim(),
      receiver_address: form.value.receiver_address.trim(),
      goods: form.value.goods.trim() || '个人寄件',
      weight_kg: Number(form.value.weight_kg) || 1,
      sender_address: loc.address || '本人寄件（扫码下单）',
      service_type: 'express',
      origin_lng: loc.lng, origin_lat: loc.lat,
      dest_lng: dest?.lng, dest_lat: dest?.lat,
    })
    saveCommon('send', {
      receiver_name: form.value.receiver_name, receiver_phone: form.value.receiver_phone,
      receiver_address: form.value.receiver_address, goods: form.value.goods, weight_kg: form.value.weight_kg,
    }).then(() => { hasCommon.value = true })
    order.value = data
    state.value = 'success'
  } catch (e) { state.value = 'ready'; toast(e.message || '下单失败') }
}

// ---------- 生成寄件码 ----------
async function generate() {
  if (!genForm.value.receiver_name.trim() || !/^1\d{10}$/.test(String(genForm.value.receiver_phone).trim())) {
    toast('请填写收件人姓名和 11 位手机号'); return
  }
  genBusy.value = true
  try {
    const blob = await api.get('/mobile/send-qrcode', { params: { ...genForm.value }, responseType: 'blob' })
    if (genUrl.value) URL.revokeObjectURL(genUrl.value)
    genUrl.value = URL.createObjectURL(blob)
    toast('寄件码已生成，让对方用 APP「扫码寄件」扫描即可')
  } catch (e) { toast(e.message || '生成失败') } finally { genBusy.value = false }
}

onMounted(() => {
  getCommon('send').then(c => {
    hasCommon.value = !!(c && (c.receiver_name || c.receiver_phone || c.receiver_address))
  })
  if (route.query.d) applyParsed(parseQr(`${location.origin}/app/#/scan-send?d=${route.query.d}`))
})
onBeforeUnmount(() => { closeScanner(); if (genUrl.value) URL.revokeObjectURL(genUrl.value) })
</script>

<template>
  <div class="page scan-page">
    <div class="hero" @click="router.back()">← 返回</div>
    <div class="tabs">
      <button :class="{ on: tab === 'scan' }" @click="tab = 'scan'">📷 扫码寄件</button>
      <button :class="{ on: tab === 'gen' }" @click="tab = 'gen'">🪪 生成寄件码</button>
    </div>

    <template v-if="tab === 'scan'">
      <div class="card intro">
        <b>扫码寄件</b>
        <p class="muted">扫描对方分享的寄件码，自动带出收件信息，确认后即可下单。</p>
      </div>

      <div v-if="state === 'success'" class="card box">
        <div class="ok">✓</div>
        <h2>寄件下单成功</h2>
        <p class="muted">运单号：<b>{{ order?.order_no }}</b></p>
        <p class="muted">{{ order?.message }}</p>
        <button class="m-btn primary" @click="router.push(`/order/${order?.order_id}`)">查看运单</button>
        <button class="m-btn ghost" @click="state = 'idle'">继续扫码</button>
      </div>

      <template v-else>
        <div v-if="state !== 'ready'" class="card box">
          <div class="ico">📦</div>
          <button v-if="!scanning" class="m-btn primary" @click="openScanner">打开摄像头扫码</button>
          <button v-else class="m-btn ghost" @click="closeScanner">关闭摄像头</button>
          <video v-show="scanning && !scanErr" ref="videoEl" class="preview" playsinline muted autoplay></video>
          <div v-if="scanErr" class="err">{{ scanErr }}</div>
          <div class="or">— 或粘贴寄件码内容 —</div>
          <textarea v-model="manual" class="inp" rows="2" placeholder="粘贴寄件码链接或内容"></textarea>
          <button class="m-btn" @click="parseManual">解析并填写</button>
          <button class="link" @click="state = 'ready'">没有寄件码？手动填写收件信息 ›</button>
          <button v-if="hasCommon" class="common-fill" @click="fillCommon">⚡ 一键填入上次寄件信息</button>
        </div>

        <div v-else class="card box">
          <h2>确认寄件信息</h2>
          <p class="muted">已识别寄件码，核对后点击下单</p>
          <div class="fields">
            <div><label>收件人</label><input v-model="form.receiver_name" class="inp" placeholder="收件人姓名" /></div>
            <div><label>手机号</label><input v-model="form.receiver_phone" class="inp" maxlength="11" inputmode="numeric" /></div>
            <div><label>收件地址</label><input v-model="form.receiver_address" class="inp" placeholder="省市区 详细地址" /></div>
            <div><label>物品</label><input v-model="form.goods" class="inp" /></div>
            <div><label>重量(kg)</label><input v-model.number="form.weight_kg" class="inp" type="number" min="0.1" step="0.1" /></div>
          </div>
          <button class="m-btn primary" :disabled="state === 'sending'" @click="submit">{{ state === 'sending' ? '提交中…' : '确认下单' }}</button>
          <button class="m-btn ghost" @click="state = 'idle'">重新扫码</button>
        </div>
      </template>
    </template>

    <template v-else>
      <div class="card box">
        <div class="ico">🪪</div>
        <h2>生成寄件码</h2>
        <p class="muted">填写收件信息生成二维码，对方用 APP「扫码寄件」扫描后自动填写。</p>
        <div class="fields">
          <div><label>收件人</label><input v-model="genForm.receiver_name" class="inp" placeholder="收件人姓名" /></div>
          <div><label>手机号</label><input v-model="genForm.receiver_phone" class="inp" maxlength="11" inputmode="numeric" /></div>
          <div><label>收件地址</label><input v-model="genForm.receiver_address" class="inp" placeholder="省市区 详细地址" /></div>
          <div><label>物品</label><input v-model="genForm.goods" class="inp" /></div>
          <div><label>重量(kg)</label><input v-model.number="genForm.weight_kg" class="inp" type="number" min="0.1" step="0.1" /></div>
        </div>
        <button class="m-btn primary" :disabled="genBusy" @click="generate">{{ genBusy ? '生成中…' : '生成寄件码' }}</button>
        <img v-if="genUrl" :src="genUrl" class="qr" alt="寄件码" />
        <p v-if="genUrl" class="muted">保存图片发给对方，或让对方直接扫码</p>
      </div>
    </template>

    <div v-if="msg" class="toast">{{ msg }}</div>
  </div>
</template>

<style scoped>
.scan-page { padding-bottom: 30px; }
.tabs { display: flex; gap: 8px; margin: 10px 0 12px; }
.tabs button { flex: 1; border: 1px solid #e5e7eb; background: #fff; border-radius: 10px; padding: 9px; font-size: 14px; color: #64748b; }
.tabs button.on { background: #2563eb; border-color: #2563eb; color: #fff; font-weight: 600; }
.intro { padding: 14px 16px; margin-bottom: 10px; }
.intro b { font-size: 15px; }
.box { text-align: center; padding: 24px 18px; }
.ico { font-size: 40px; margin-bottom: 10px; }
h2 { font-size: 18px; margin: 0 0 8px; }
.muted { color: #9ca3af; font-size: 13px; line-height: 1.6; }
.muted b { color: #2563eb; }
.err { color: #dc2626; font-size: 13px; line-height: 1.6; margin: 10px 0; }
.preview { width: 100%; max-width: 320px; aspect-ratio: 3/4; object-fit: cover; border-radius: 12px; margin: 12px auto; background: #000; }
.or { color: #cbd5e1; font-size: 12px; margin: 16px 0 10px; }
.fields { display: flex; flex-direction: column; gap: 10px; text-align: left; margin: 16px 0; }
.fields > div { display: flex; align-items: center; gap: 8px; }
.fields label { width: 66px; flex-shrink: 0; color: #64748b; font-size: 13px; }
.inp { flex: 1; width: 100%; border: 1px solid #e5e7eb; border-radius: 9px; padding: 9px 10px; font-size: 14px; background: #f9fafb; }
.qr { width: 200px; height: 200px; margin: 16px auto 4px; display: block; border: 1px solid #e5e7eb; border-radius: 10px; }
.ok { width: 52px; height: 52px; border-radius: 50%; background: #059669; color: #fff; font-size: 28px; display: flex; align-items: center; justify-content: center; margin: 0 auto 14px; }
.m-btn { width: 100%; margin-top: 8px; }
.m-btn.primary { background: #2563eb; color: #fff; border: none; }
.m-btn.ghost { background: #f3f4f6; color: #475569; border: none; }
.m-btn:disabled { opacity: .6; }
.link { background: none; border: none; color: #2563eb; font-size: 13px; margin-top: 14px; cursor: pointer; }
.common-fill { display: block; width: 100%; margin-top: 10px; padding: 10px; border-radius: 9px; background: #eff6ff; color: #2563eb; font-size: 13px; }
.toast { position: fixed; left: 50%; bottom: 40px; transform: translateX(-50%); background: rgba(15,23,42,.88); color: #fff; padding: 9px 16px; border-radius: 20px; font-size: 13px; z-index: 99; max-width: 88%; text-align: center; }
</style>
