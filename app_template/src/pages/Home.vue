<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api'

const router = useRouter()
const user = JSON.parse(localStorage.getItem('app_user') || '{}')
const orders = ref([])
const loading = ref(true)
const city = ref(localStorage.getItem('app_city') || '杭州')
const cityOpen = ref(false)
const cities = ['杭州', '上海', '北京', '广州', '深圳', '成都', '保定', '宁波']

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

function chooseCity(c) {
  city.value = c
  localStorage.setItem('app_city', c)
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
})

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
        <button class="city" @click="cityOpen = !cityOpen">📍 {{ city }} ▾</button>
        <span class="ai" @click="router.push('/ai')">✨ AI助手 · 寄件查件找功能</span>
      </div>
      <div v-if="cityOpen" class="city-pop">
        <span v-for="c in cities" :key="c" :class="{ on: c === city }" @click="chooseCity(c)">{{ c }}</span>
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
  </div>
</template>

<style scoped>
.topbar { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.city { background: rgba(255,255,255,.2); color: #fff; border-radius: 14px; padding: 4px 10px; font-size: 13px; }
.ai { font-size: 12px; opacity: .95; background: rgba(0,0,0,.16); padding: 5px 10px; border-radius: 14px; }
.city-pop { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0 0; }
.city-pop span { font-size: 12px; padding: 3px 9px; border-radius: 12px; background: rgba(255,255,255,.2); }
.city-pop span.on { background: #fff; color: #2563eb; }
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
</style>
