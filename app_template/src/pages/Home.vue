<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api'

const router = useRouter()
const user = JSON.parse(localStorage.getItem('app_user') || '{}')
const orders = ref([])
const loading = ref(true)
const videos = [
  { title: '干线运输', src: '/app/promo/highway.mp4', poster: '/app/promo/highway.jpg' },
  { title: '智慧仓储', src: '/app/promo/warehouse.mp4', poster: '/app/promo/warehouse.jpg' },
  { title: '数据驱动', src: '/app/promo/data.mp4', poster: '/app/promo/data.jpg' },
]
const videoIdx = ref(0)
const player = ref(null)
const autoPlay = ref(true)
const videoFailed = ref(false)
const videoKey = ref(0)

const STATUS_ICON = { pending: '📥', picked: '📮', transit: '🚚', delivered: '✅', exception: '⚠️' }

async function load() {
  try {
    orders.value = await api.get('/mobile/my-orders')
  } catch (e) { /* 401 已由拦截器处理 */ }
  loading.value = false
}
onMounted(() => {
  load()
  // 宣传视频自动轮播（浏览器允许静音自动播放；被拦截则等用户点击）
  player.value?.play().catch(() => {})
})

function play(e) {
  const v = e.target
  if (v.paused) { v.play().catch(() => {}); autoPlay.value = true }
  else { v.pause(); autoPlay.value = false }
}

// 播完自动切下一条，循环轮播
function onEnded() {
  videoIdx.value = (videoIdx.value + 1) % videos.length
  videoFailed.value = false
  videoKey.value++
  requestAnimationFrame(() => {
    player.value?.play().catch(() => {})
  })
}

function onVideoError() { videoFailed.value = true }

function switchVideo(i) {
  videoIdx.value = i
  videoFailed.value = false
  videoKey.value++
  requestAnimationFrame(() => player.value?.play().catch(() => {}))
}

function retryVideo() {
  videoFailed.value = false
  videoKey.value++
  requestAnimationFrame(() => player.value?.play().catch(() => {}))
}
</script>

<template>
  <div class="page">
    <div class="hero">
      <h1>智运到家(123)</h1>
      <p>{{ user.username }} · 快递动态实时掌握</p>
    </div>

    <!-- 功能入口 -->
    <div class="card" style="margin-top:-30px">
      <div class="entry-grid">
        <div class="entry" @click="router.push('/branches')"><div class="ico">📍</div><div class="txt">附近网点</div></div>
        <div class="entry" @click="router.push('/branches?send=1')"><div class="ico">📤</div><div class="txt">我要寄件</div></div>
        <div class="entry" @click="router.push('/mall')"><div class="ico">🛍️</div><div class="txt">商城购物</div></div>
        <div class="entry" @click="router.push('/me')"><div class="ico">🎬</div><div class="txt">品牌视频</div></div>
      </div>
    </div>

    <!-- 品牌宣传视频（自动轮流播放，点击暂停） -->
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
        <span>视频暂时无法播放</span>
        <button @click="retryVideo">点此重试</button>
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
.sec-head { display: flex; justify-content: space-between; align-items: center; margin: 4px 2px 10px; }
.sec-head b { font-size: 15px; }
.v-tabs { display: flex; gap: 14px; margin-bottom: 8px; }
.v-tabs span { font-size: 13px; color: #6b7280; padding: 3px 10px; border-radius: 999px; background: #f3f4f6; }
.v-tabs span.on { color: #2563eb; background: #eff6ff; font-weight: 600; }
.promo { width: 100%; aspect-ratio: 16/9; border-radius: 10px; object-fit: cover; display: block; background: #0f172a; }
.video-fallback { width: 100%; aspect-ratio: 16/9; border-radius: 10px; background-size: cover; background-position: center; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; color: #fff; font-size: 13px; background-color: #0f172a; }
.video-fallback button { background: rgba(255,255,255,.92); color: #1d4ed8; border: none; border-radius: 16px; padding: 6px 16px; font-size: 13px; }
</style>
