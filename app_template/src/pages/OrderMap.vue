<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '../api'

const route = useRoute()
const router = useRouter()
const data = ref(null)
const error = ref('')
const mapFailed = ref(false)
let map = null
let driving = null

// 高德开放平台申请的 Web端(JS API) key，替换后即可显示内嵌地图与实时路况。
// 个人使用请在控制台配置 Referer 白名单（120.55.102.191），商用请走后端代理。
const AMAP_KEY = '请到高德开放平台申请 Web端(JS API) key 并替换此占位符'
const hasKey = computed(() => AMAP_KEY && !AMAP_KEY.includes('请到') && !AMAP_KEY.includes('placeholder'))

// 无需 key 的高德网页版路线（含实时路况），作为未配置 key 时的兜底
const amapLink = computed(() => {
  if (!data.value) return '#'
  const { origin, dest } = data.value
  const from = `${origin.lng},${origin.lat},${origin.name}`
  const to = `${dest.lng},${dest.lat},${dest.name}`
  return `https://uri.amap.com/navigation?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}&mode=car&policy=1&coordinate=gaode&callnative=0&src=zhiyun`
})

onMounted(async () => {
  try {
    data.value = await api.get(`/mobile/my-orders/${route.params.id}/map`)
  } catch (e) {
    error.value = e.message
    return
  }
  await nextTick()
  if (hasKey.value) loadAmap()
})

function loadAmap() {
  if (window.AMap) { initMap(); return }
  const s = document.createElement('script')
  s.src = `https://webapi.amap.com/maps?v=2.0&key=${encodeURIComponent(AMAP_KEY)}&plugin=AMap.Traffic,AMap.Driving`
  s.onerror = () => { mapFailed.value = true }
  s.onload = () => initMap()
  document.head.appendChild(s)
}

function pinIcon(color, glyph) {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="34" height="44" viewBox="0 0 34 44"><path d="M17 2C8.7 2 2 8.7 2 17c0 10.5 15 25 15 25s15-14.5 15-25C32 8.7 25.3 2 17 2z" fill="${color}" stroke="#ffffff" stroke-width="2"/><circle cx="17" cy="17" r="9" fill="#ffffff"/><text x="17" y="22" font-size="12" text-anchor="middle" fill="${color}" font-family="sans-serif">${glyph}</text></svg>`
  const image = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg)
  const A = window.AMap
  return new A.Icon({ size: new A.Size(34, 44), image, imageSize: new A.Size(34, 44), anchor: new A.Point(17, 44) })
}

function initMap() {
  try {
    const A = window.AMap
    const { origin, dest, progress } = data.value
    const el = document.getElementById('amap-container')
    if (!el) return
    map = new A.Map('amap-container', {
      center: [(origin.lng + dest.lng) / 2, (origin.lat + dest.lat) / 2],
      zoom: 10, resizeEnable: true, viewMode: '2D',
    })
    // 实时交通路况图层
    map.add(new A.Traffic({ zIndex: 5 }))

    const start = new A.Marker({ position: [origin.lng, origin.lat], icon: pinIcon('#16a34a', '起'), title: origin.name })
    const end = new A.Marker({ position: [dest.lng, dest.lat], icon: pinIcon('#dc2626', '终'), title: dest.name })
    map.add([start, end])

    driving = new A.Driving({
      map, policy: A.DrivingPolicy.LEAST_TIME, showTraffic: true, hideMarkers: true,
    })
    driving.search(new A.LngLat(origin.lng, origin.lat), new A.LngLat(dest.lng, dest.lat), (status, result) => {
      if (status !== 'complete') return
      const path = result.routes?.[0]?.steps?.flatMap(s => s.path || []) || []
      if (!path.length) return
      const idx = Math.min(path.length - 1, Math.max(0, Math.floor(path.length * progress)))
      const p = path[idx]
      const car = new A.Marker({ position: [p.lng, p.lat], icon: pinIcon('#2563eb', '车'), title: '车辆估算位置' })
      map.add(car)
      map.setFitView([start, end, car], false, [40, 40, 40, 40])
    })
  } catch (e) {
    mapFailed.value = true
  }
}

onBeforeUnmount(() => {
  driving?.clear?.()
  map?.destroy?.()
  map = null
  driving = null
})
</script>

<template>
  <div class="page" style="padding-top:0">
    <div class="hero" @click="router.back()">← 返回</div>

    <div v-if="error" class="card">{{ error }}</div>
    <template v-else-if="data">
      <div class="card map-card">
        <div class="map-head">
          <b>🗺️ 运输路线 · 实时路况</b>
          <span class="status">{{ data.status_label }}</span>
        </div>
        <div v-show="hasKey && !mapFailed" id="amap-container" class="map-box"></div>

        <div v-if="!hasKey || mapFailed" class="map-fallback">
          <div class="fb-ico">🗺️</div>
          <b>查看沿途实时路况</b>
          <p>使用高德地图打开运输路线，可查看道路拥堵、红绿灯与预计通行时间。</p>
          <a :href="amapLink" target="_blank" rel="noopener">打开高德地图看路况 →</a>
        </div>

        <div v-if="hasKey && !mapFailed" class="legend">
          <span><i class="dot green"></i>畅通</span>
          <span><i class="dot orange"></i>缓行</span>
          <span><i class="dot red"></i>拥堵</span>
          <span class="legend-tip">路况来自高德实时交通</span>
        </div>
      </div>

      <div class="card">
        <b>运输概况</b>
        <div class="route">
          <div class="route-line"><i class="dot green"></i><span>{{ data.origin.name }}</span></div>
          <div class="route-line"><i class="dot red"></i><span>{{ data.dest.name }}</span></div>
        </div>
        <div class="progress-label">运输进度 · {{ Math.round(data.progress * 100) }}%</div>
        <div class="progress-track"><div class="progress-fill" :style="{ width: (data.progress * 100) + '%' }"></div></div>
        <div v-if="data.driver || data.vehicle" class="driver">
          运输员：{{ data.driver?.name || '待分配' }}
          <span v-if="data.vehicle"> · {{ data.vehicle.plate }}</span>
        </div>
      </div>

      <div v-if="data.tracks.length" class="card">
        <b>最新轨迹</b>
        <div v-for="t in data.tracks.slice(-3).reverse()" :key="t.created_at + t.status" class="track">
          <span class="track-note">{{ t.note || t.location }}</span>
          <span class="muted">{{ t.created_at }} · {{ t.location }}</span>
        </div>
      </div>

      <p class="disclaimer">演示说明：网点坐标为系统模拟数据，车辆位置按运输进度估算，不代表真实 GPS 定位；道路拥堵信息来自高德实时交通。</p>
    </template>
  </div>
</template>

<style scoped>
.map-card { padding: 0; overflow: hidden; }
.map-head { display: flex; align-items: center; justify-content: space-between; padding: 12px 14px; }
.map-head .status { font-size: 12px; color: #2563eb; background: #eff6ff; border-radius: 10px; padding: 2px 8px; }
.map-box { width: 100%; height: 52vh; min-height: 340px; background: #e8edf5; }
.map-fallback { padding: 34px 22px; text-align: center; background: #f8fafc; border-top: 1px solid #eef2f7; }
.fb-ico { font-size: 34px; margin-bottom: 8px; }
.map-fallback b { font-size: 15px; color: #1f2937; }
.map-fallback p { font-size: 12px; color: #6b7280; line-height: 1.7; margin: 8px 0 14px; }
.map-fallback a { display: inline-block; background: #2563eb; color: #fff; font-size: 13px; border-radius: 20px; padding: 9px 18px; text-decoration: none; }
.legend { display: flex; align-items: center; gap: 14px; padding: 10px 14px; font-size: 11px; color: #6b7280; }
.legend .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 4px; }
.dot.green { background: #16a34a; }
.dot.orange { background: #f59e0b; }
.dot.red { background: #dc2626; }
.legend-tip { margin-left: auto; }
.route { margin: 8px 0 14px; }
.route-line { display: flex; align-items: center; gap: 8px; font-size: 14px; padding: 3px 0; }
.progress-label { font-size: 12px; color: #6b7280; margin-bottom: 6px; }
.progress-track { height: 8px; background: #e5e7eb; border-radius: 4px; overflow: hidden; }
.progress-fill { height: 100%; background: #2563eb; border-radius: 4px; }
.driver { font-size: 13px; color: #4b5563; margin-top: 10px; }
.track { display: flex; flex-direction: column; gap: 2px; padding: 7px 0; border-bottom: 1px solid #f3f4f6; }
.track:last-child { border-bottom: 0; }
.track-note { font-size: 13px; }
.muted { font-size: 11px; color: #9ca3af; }
.disclaimer { font-size: 11px; color: #9ca3af; line-height: 1.6; padding: 0 4px 12px; margin: 0; }
</style>
