<script setup>
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api'
import { getPosition, readLoc, saveLoc, reverseCity, watchPosition, requestBluetooth, validCN } from '../geo'

const router = useRouter()
const user = JSON.parse(localStorage.getItem('app_user') || '{}')
const orders = ref([])
const loading = ref(true)
const saved = readLoc()
const city = ref(saved?.city || '定位中…')
const cityOpen = ref(false)
const cities = ['杭州', '上海', '北京', '广州', '深圳', '成都', '保定', '宁波']
const CITY_POS = { 杭州: [120.15, 30.28], 上海: [121.47, 31.23], 北京: [116.40, 39.90], 广州: [113.26, 23.13], 深圳: [114.06, 22.54], 成都: [104.07, 30.67], 保定: [115.47, 38.87], 宁波: [121.55, 29.87] }
const showLocAsk = ref(!localStorage.getItem('app_geo_asked'))
const locating = ref(false)
const locText = ref(saved?.source || '')
const toast = ref('')
let stopWatch = null
let toastTimer = null

const videos = [
  { title: '干线运输', src: '/app/promo/highway.mp4', poster: '/app/promo/highway.jpg' },
  { title: '智慧仓储', src: '/app/promo/warehouse.mp4', poster: '/app/promo/warehouse.jpg' },
  { title: '数据驱动', src: '/app/promo/data.mp4', poster: '/app/promo/data.jpg' },
]
const videoIdx = ref(0)
const player = ref(null)
const videoFailed = ref(false)
const videoKey = ref(0)

const STATUS_ICON = { pending: '📥', picked: '📮', transit: '🚚', delivered: '✅', exception: '⚠️', returning: '↩️', refunded: '💰' }

// 首页服务宫格：点 service 进入寄件页并带服务类型
const services = [
  { key: 'errand', ico: '🛵', label: '顺丰跑腿' },
  { key: 'intl', ico: '✈️', label: '国际寄递' },
  { key: 'coldchain', ico: '❄️', label: '冷链服务' },
  { key: 'fresh', ico: '🥬', label: '生鲜寄' },
  { key: 'logistics', ico: '🚚', label: '货运用车' },
  { key: 'express', ico: '📷', label: '扫码寄件' },
  { key: 'bulk', ico: '📚', label: '批量寄' },
  { key: 'locker', ico: '📮', label: '快递柜寄' },
  { key: 'station', ico: '🏪', label: '服务点自寄' },
  { key: 'return', ico: '↩️', label: '网购退货' },
  { key: 'cod', ico: '💰', label: '代收货款' },
  { key: 'fresh', ico: '🍎', label: '生鲜专送' },
]
const page = ref(0)
const perPage = 8
const pagedServices = () => services.slice(page.value * perPage, (page.value + 1) * perPage)

function toastMsg(msg) { toast.value = msg; clearTimeout(toastTimer); toastTimer = setTimeout(() => { toast.value = '' }, 2500) }

// 应用实时定位结果：更新顶部城市并保存到本地供网点页/下次进入复用
function applyLoc(p) {
  city.value = p.city || city.value
  locText.value = p.source || ''
  saveLoc({ lng: p.lng, lat: p.lat, city: city.value, district: p.district || '', address: p.address || '', source: p.source || '', accuracy: p.accuracy || 0 })
}

async function locate(silent = false) {
  if (locating.value) return
  locating.value = true
  if (!silent) toastMsg('正在获取您的实时位置…')
  try {
    const p = await getPosition()
    const addr = p.city ? p : await reverseCity(p.lng, p.lat)
    applyLoc({ ...p, city: addr?.city || p.city || city.value, district: addr?.district || '', address: addr?.address || '' })
    if (!silent) toastMsg(`已定位到 ${city.value} · ${p.source}`)
    if (p.source.includes('GPS')) startWatch()
  } catch (e) {
    if (!silent) toastMsg('定位失败：' + e.message)
  } finally { locating.value = false }
}

// 位置变化时更新坐标（附近网点/运费按此实时计算），城市文案保持上次定位结果
function startWatch() {
  stopWatch?.()
  stopWatch = watchPosition(p => {
    const last = readLoc() || {}
    applyLoc({ ...p, city: last.city || city.value, district: last.district || '', address: last.address || '' })
  })
}

// 首次进入：弹窗引导开启蓝牙 + 定位权限，然后按用户实时位置定位
async function enableLocation() {
  localStorage.setItem('app_geo_asked', '1')
  showLocAsk.value = false
  const btOk = await requestBluetooth()
  if (!btOk && !navigator.bluetooth) toastMsg('当前浏览器不支持蓝牙检测，请到系统设置开启蓝牙')
  await locate()
}

function skipLocation() {
  localStorage.setItem('app_geo_asked', '1')
  showLocAsk.value = false
  city.value = saved?.city || '杭州'
  locText.value = '手动选择城市'
  cityOpen.value = true
}

function chooseCity(c) {
  city.value = c
  const [lng, lat] = CITY_POS[c] || [120.15, 30.28]
  applyLoc({ lng, lat, city: c, district: '', address: '', source: '手动选择（定位兜底）' })
  stopWatch?.(); stopWatch = null
  cityOpen.value = false
}
function send(service) {
  router.push(`/branches?send=1&service=${service}`)
}
function scan() { router.push('/scan-confirm') }

async function load() {
  try { orders.value = await api.get('/mobile/my-orders') }
  catch (e) { /* 401 已由拦截器处理 */ }
  loading.value = false
}
onMounted(() => {
  load()
  player.value?.play().catch(() => {})
  // 已授权过的用户直接进入即按实时位置刷新；首次进入等待弹窗确认
  if (!showLocAsk.value) {
    if (saved && validCN(saved.lng, saved.lat)) city.value = saved.city || '定位中…'
    locate(true)
  }
})
onBeforeUnmount(() => { stopWatch?.(); clearTimeout(toastTimer) })

function play(e) {
  const v = e.target
  if (v.paused) { v.play().catch(() => {}); } else { v.pause(); }
}
function onEnded() {
  videoIdx.value = (videoIdx.value + 1) % videos.length
  videoFailed.value = false
  videoKey.value++
  requestAnimationFrame(() => player.value?.play().catch(() => {}))
}
function onVideoError() { videoFailed.value = true }
function switchVideo(i) {
  videoIdx.value = i; videoFailed.value = false; videoKey.value++
  requestAnimationFrame(() => player.value?.play().catch(() => {}))
}
function retryVideo() { videoFailed.value = false; videoKey.value++; requestAnimationFrame(() => player.value?.play().catch(() => {})) }
</script>

<template>
  <div class="page home">
    <div class="hero">
      <div class="topbar">
        <button class="city" @click="cityOpen = !cityOpen">📍 {{ locating ? '定位中…' : city }} ▾</button>
        <span class="ai" @click="router.push('/ai')">✨ AI助手 · 寄件查件找功能</span>
      </div>
      <div v-if="cityOpen" class="city-pop">
        <span class="relocate" @click="cityOpen = false; locate()">🎯 重新定位</span>
        <span v-for="c in cities" :key="c" :class="{ on: c === city }" @click="chooseCity(c)">{{ c }}</span>
        <em>{{ locText || '定位失败时可手动选择城市' }}</em>
      </div>
      <h1>智运到家</h1>
      <p>{{ user.username || '用户' }} · 快递动态实时掌握</p>
    </div>

    <!-- 营销横幅 -->
    <div class="card banners" style="margin-top:-30px">
      <div class="banner main-banner" @click="router.push('/benefits')">
        <div>
          <b>家庭互寄 8 折 ×10 张</b>
          <div class="muted">最高省 600 元 · 立即领取</div>
        </div>
        <span class="cta">立即领取</span>
      </div>
      <div class="banner dual">
        <div @click="router.push('/benefits')">👑 <b>大众会员</b><span>领专属优惠 ›</span></div>
        <div @click="router.push('/member')">💰 <b>充值返利</b><span>多充多返 ›</span></div>
      </div>
    </div>

    <!-- 两大主入口 -->
    <div class="card mains">
      <div class="main-entry" @click="send('express')">
        <div class="ico express">📦</div>
        <div><b>寄快递</b><span>一小时上门取件</span></div>
      </div>
      <div class="main-entry" @click="send('logistics')">
        <div class="ico logistics">🚚</div>
        <div><b>发物流</b><span>大件 / 零担 / 整车</span></div>
      </div>
    </div>

    <!-- 服务宫格 -->
    <div class="card services">
      <div class="grid">
        <div v-for="(s, i) in pagedServices()" :key="i" class="svc" @click="s.key === 'express' ? scan() : send(s.key)">
          <div class="svc-ico">{{ s.ico }}</div>
          <span>{{ s.label }}</span>
        </div>
      </div>
      <div class="dots">
        <i :class="{ on: page === 0 }" @click="page = 0"></i>
        <i :class="{ on: page === 1 }" @click="page = 1"></i>
      </div>
    </div>

    <!-- 超值券包 -->
    <div class="card pack" @click="router.push('/benefits')">
      <div class="pack-left">
        <b>超值券包</b><span>寄件立省 · ¥3 立减券 · 9.2 折券</span>
      </div>
      <span class="pack-btn">去抢购</span>
    </div>

    <!-- 悬浮服务条 -->
    <div class="floatbar">
      <span @click="router.push('/chat')">🎧 联系客服</span>
      <span @click="router.push('/track')">🔍 服务查询</span>
      <span class="voice" @click="router.push('/ai')">✨ AI助手 · 按住说话</span>
    </div>

    <!-- 品牌宣传视频 -->
    <div class="card">
      <div class="sec-head">
        <b>品牌宣传</b>
        <span class="muted">{{ videos[videoIdx].title }} · 自动轮播 {{ videoIdx + 1 }}/{{ videos.length }}</span>
      </div>
      <video v-show="!videoFailed" :key="videoIdx + '-' + videoKey" ref="player" class="promo"
             :poster="videos[videoIdx].poster" muted playsinline webkit-playsinline
             preload="metadata" @click="play" @ended="onEnded" @error="onVideoError">
        <source :src="videos[videoIdx].src" type="video/mp4" />
      </video>
      <div v-if="videoFailed" class="video-fallback" :style="{ backgroundImage: `url(${videos[videoIdx].poster})` }">
        <span>视频暂时无法播放</span><button @click="retryVideo">点此重试</button>
      </div>
      <div class="v-tabs">
        <span v-for="(v, i) in videos" :key="v.title" :class="{ on: videoIdx === i }" @click="switchVideo(i)">{{ v.title }}</span>
      </div>
    </div>

    <!-- 我的快递 -->
    <div class="sec-head"><b>我的快递</b><span class="muted">共 {{ orders.length }} 件</span></div>
    <div v-if="loading" class="empty">加载中…</div>
    <div v-else-if="!orders.length" class="empty">暂无快递，去商城下一单试试吧 🛍️</div>
    <div v-for="o in orders" :key="o.id" class="card order-card" @click="router.push(`/order/${o.id}`)">
      <div class="status-icon">{{ STATUS_ICON[o.status] || '📦' }}</div>
      <div class="mid">
        <div class="no">{{ o.order_no }} · {{ o.role }}</div>
        <div class="goods">{{ o.goods }}</div>
        <div class="muted">{{ o.created_at }} · {{ o.weight_kg }}kg</div>
      </div>
      <span class="badge" :class="o.status">{{ o.status_label }}</span>
    </div>

    <!-- 首次进入：定位 + 蓝牙授权提示 -->
    <div v-if="showLocAsk" class="loc-mask">
      <div class="loc-ask">
        <div class="loc-ico">📍</div>
        <h3>开启定位，发现身边寄递服务</h3>
        <p>首次使用需要获取您的所在地，用于展示附近网点、实时路况与准确运费。开启蓝牙可扫描附近快递柜和网点，让定位更精准。</p>
        <div class="loc-steps">
          <span>① 打开手机<strong>蓝牙</strong></span>
          <span>② 允许<strong>定位权限</strong>（GPS / Wi-Fi）</span>
        </div>
        <button class="btn-primary" :disabled="locating" @click="enableLocation">{{ locating ? '定位中…' : '开启蓝牙并允许定位' }}</button>
        <button class="btn-ghost" @click="skipLocation">暂不开启，手动选择城市</button>
      </div>
    </div>
    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.topbar { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.city { background: rgba(255,255,255,.2); color: #fff; border-radius: 14px; padding: 4px 10px; font-size: 13px; }
.ai { font-size: 12px; opacity: .95; background: rgba(0,0,0,.16); padding: 5px 10px; border-radius: 14px; }
.city-pop { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0 0; }
.city-pop span { font-size: 12px; padding: 3px 9px; border-radius: 12px; background: rgba(255,255,255,.2); }
.city-pop span.on { background: #fff; color: #2563eb; }
.city-pop span.relocate { background: rgba(255,255,255,.95); color: #2563eb; font-weight: 600; }
.city-pop em { width: 100%; font-size: 11px; font-style: normal; opacity: .8; }
.hero h1 { margin-top: 10px; }
.banners .banner { border-radius: 10px; padding: 12px; margin-bottom: 8px; display: flex; justify-content: space-between; align-items: center; }
.banners .banner:last-child { margin-bottom: 0; }
.main-banner { background: linear-gradient(90deg, #fff1f2, #ffe4e6); }
.main-banner b { color: #be123c; font-size: 16px; }
.main-banner .muted { color: #e11d48; }
.cta { background: #e11d48; color: #fff; font-size: 12px; padding: 5px 12px; border-radius: 14px; }
.dual { gap: 8px; background: transparent !important; padding: 0 !important; }
.dual div { flex: 1; background: #fffbeb; padding: 10px; display: flex; align-items: center; gap: 4px; flex-wrap: wrap; }
.dual div:last-child { background: #eff6ff; }
.dual b { font-size: 13px; }
.dual span { font-size: 11px; color: #9ca3af; width: 100%; }
.mains { display: flex; gap: 10px; }
.main-entry { flex: 1; display: flex; align-items: center; gap: 10px; padding: 8px; border-radius: 10px; }
.main-entry .ico { width: 40px; height: 40px; border-radius: 12px; display: flex; align-items: center; justify-content: center; font-size: 22px; }
.main-entry .ico.express { background: #fff1f2; }
.main-entry .ico.logistics { background: #eff6ff; }
.main-entry b { display: block; font-size: 15px; }
.main-entry span { font-size: 11px; color: #9ca3af; }
.services .grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px 4px; }
.svc { text-align: center; }
.svc-ico { width: 42px; height: 42px; margin: 0 auto 4px; border-radius: 14px; background: #f3f6ff; display: flex; align-items: center; justify-content: center; font-size: 22px; }
.svc span { font-size: 11px; color: #6b7280; }
.dots { display: flex; justify-content: center; gap: 5px; margin-top: 12px; }
.dots i { width: 6px; height: 6px; border-radius: 3px; background: #d1d5db; }
.dots i.on { width: 14px; background: #2563eb; }
.pack { display: flex; justify-content: space-between; align-items: center; background: linear-gradient(90deg, #fff7ed, #ffedd5); }
.pack-left b { display: block; font-size: 15px; color: #c2410c; }
.pack-left span { font-size: 11px; color: #9a3412; }
.pack-btn { background: #ea580c; color: #fff; font-size: 12px; border-radius: 14px; padding: 5px 12px; }
.floatbar { display: flex; gap: 6px; align-items: center; margin-bottom: 12px; }
.floatbar span { flex: 1; text-align: center; font-size: 11px; background: #fff; padding: 9px 2px; border-radius: 10px; }
.floatbar .voice { flex: 1.4; background: #eff6ff; color: #2563eb; }
.sec-head { display: flex; justify-content: space-between; align-items: center; margin: 4px 2px 10px; }
.sec-head b { font-size: 15px; }
.v-tabs { display: flex; gap: 14px; margin-bottom: 8px; }
.v-tabs span { font-size: 13px; color: #6b7280; padding: 3px 10px; border-radius: 999px; background: #f3f4f6; }
.v-tabs span.on { color: #2563eb; background: #eff6ff; font-weight: 600; }
.promo { width: 100%; aspect-ratio: 16/9; border-radius: 10px; object-fit: cover; display: block; background: #0f172a; }
.video-fallback { width: 100%; aspect-ratio: 16/9; border-radius: 10px; background-size: cover; background-position: center; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; color: #fff; font-size: 13px; background-color: #0f172a; }
.video-fallback button { background: rgba(255,255,255,.92); color: #1d4ed8; border: none; border-radius: 16px; padding: 6px 16px; font-size: 13px; }
.loc-mask { position: fixed; inset: 0; background: rgba(0,0,0,.45); z-index: 50; display: flex; align-items: center; justify-content: center; padding: 20px; }
.loc-ask { width: 100%; max-width: 400px; background: #fff; border-radius: 18px; padding: 22px 20px; text-align: center; }
.loc-ico { font-size: 38px; }
.loc-ask h3 { font-size: 17px; margin: 6px 0 10px; }
.loc-ask p { font-size: 13px; color: #6b7280; line-height: 1.6; }
.loc-steps { display: flex; flex-direction: column; gap: 6px; margin: 14px 0 4px; }
.loc-steps span { font-size: 13px; background: #eff6ff; color: #1d4ed8; padding: 8px; border-radius: 10px; }
.loc-ask .btn-ghost { margin-top: 8px; }
.toast { position: fixed; left: 50%; bottom: 90px; transform: translateX(-50%); z-index: 60; background: rgba(17,24,39,.9); color: #fff; font-size: 12px; padding: 9px 16px; border-radius: 16px; white-space: nowrap; }
</style>
