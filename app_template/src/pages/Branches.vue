<script setup>
import { onMounted, onBeforeUnmount, ref, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '../api'
import { geocode, loadAmap } from '../amap'
import { readLoc } from '../geo'
import { getCommon, saveCommon } from '../commonInfo'
import SwitchBar from '../components/SwitchBar.vue'

const groupItems = [
  { label: '网点', ico: '🏪', path: '/branches' },
  { label: '商城', ico: '🛍️', path: '/mall' },
]

const route = useRoute()
const router = useRouter()
const list = ref([])
// 初始用首页保存的实时坐标，避免先闪回默认杭州；随后 locate() 再刷新
const savedLoc = readLoc()
const pos = ref(savedLoc && validCN(savedLoc.lng, savedLoc.lat) ? [savedLoc.lng, savedLoc.lat] : [120.15, 30.28])
const loc = ref({ source: '定位中…', accuracy: 0, time: '' })
const city = ref(savedLoc?.city || '')
const active = ref(null)
const toast = ref('')
const mapReady = ref(false)
const searching = ref(false)
let map = null, meMarker = null, branchMarkers = [], watchId = null, lastSearchPos = null

const CITIES = {
  '杭州': [120.15, 30.28], '上海': [121.47, 31.23], '南京': [118.78, 32.06],
  '北京': [116.40, 39.90], '广州': [113.26, 23.13], '深圳': [114.06, 22.54],
  '成都': [104.07, 30.67], '武汉': [114.31, 30.60],
}
const cityName = computed(() => city.value || '定位中…')
let lastGeoPos = null

// 逆地理编码：实时坐标 → 当前城市名（位置变化超过 2km 才重新反查）
function geocodeCity(lng, lat) {
  if (!window.AMap || !window.AMap.Geocoder) return
  if (lastGeoPos && haversine(lastGeoPos[0], lastGeoPos[1], lng, lat) < 2) return
  lastGeoPos = [lng, lat]
  const geocoder = new window.AMap.Geocoder({ city: '', radius: 1000 })
  geocoder.getAddress([lng, lat], (status, result) => {
    if (status === 'complete' && result.regeocode) {
      const ac = result.regeocode.addressComponent || {}
      city.value = (ac.city || ac.province || '').replace(/市$/, '')
    }
  })
}

// 坐标合法性：中国范围（过滤掉落到国外的错误定位）
function validCN(lng, lat) { return lng > 73 && lng < 136 && lat > 17 && lat < 54 }
function haversine(lon1, lat1, lon2, lat2) {
  const r = 6371, p1 = lat1 * Math.PI / 180, p2 = lat2 * Math.PI / 180
  const dp = (lat2 - lat1) * Math.PI / 180, dl = (lon2 - lon1) * Math.PI / 180
  const a = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2
  return Math.round(2 * r * Math.asin(Math.sqrt(a)) * 100) / 100
}
function refreshDistances() {
  list.value.forEach(b => { b.distance_km = haversine(pos.value[0], pos.value[1], b.lon, b.lat) })
  list.value.sort((a, b) => a.distance_km - b.distance_km)
  if (mapReady.value) updateMeMarker()
}
function fmtDist(d) { return d < 1 ? Math.round(d * 1000) + ' m' : d.toFixed(1) + ' km' }

// ---------- 附近真实快递点：高德 POI 搜索 ----------
// 把高德 POI 转成统一结构；id 用 poi_ 前缀避免与自有网点冲突
function poiToBranch(poi) {
  const lon = poi.location?.lng, lat = poi.location?.lat
  if (lon == null || lat == null) return null
  return {
    id: 'poi_' + poi.id,
    name: poi.name,
    city: poi.cityname || poi.adname || '',
    address: poi.address || '',
    phone: poi.tel || '',
    code: '快递点',
    lon, lat,
    distance_km: haversine(pos.value[0], pos.value[1], lon, lat),
    source: 'poi',
  }
}

// 以实时坐标搜索周围真实快递点（半径 8km，关键词按优先级尝试）
async function searchNearbyPois() {
  if (!window.AMap || !window.AMap.PlaceSearch) return []
  const keywords = ['快递网点', '快递', '物流']
  for (const kw of keywords) {
    const got = await new Promise(resolve => {
      const ps = new window.AMap.PlaceSearch({ pageSize: 40, pageIndex: 1, extensions: 'base' })
      ps.searchNearBy(kw, [pos.value[0], pos.value[1]], 8000, (status, result) => {
        if (status === 'complete' && result.poiList?.pois?.length) {
          resolve(result.poiList.pois.map(poiToBranch).filter(Boolean))
        } else resolve([])
      })
    })
    if (got.length) return got
  }
  return []
}

async function loadBranches() {
  searching.value = true
  try {
    // 1) 实时坐标搜索周围真实快递点（核心）
    let pois = []
    try { pois = await searchNearbyPois() } catch { /* POI 失败不影响自有网点 */ }

    // 2) 自有网点作为补充
    let own = []
    try { own = await api.get(`/mobile/nearby?lat=${pos.value[1]}&lon=${pos.value[0]}`) } catch { /* ignore */ }

    // 3) 合并：POI 全保留，自有网点只在 30km 内才插入（避免外省网点刷屏）
    const nearOwn = own.filter(b => haversine(pos.value[0], pos.value[1], b.lon, b.lat) <= 30)
    const merged = [...pois, ...nearOwn]

    // 4) 按距离排序后只保留最近 4 个；周围无点时用自有网点兜底
    list.value = merged.length ? merged : own
    refreshDistances()
    list.value = list.value.slice(0, 4)
    if (mapReady.value) renderMarkers()
    if (!merged.length && !own.length) toastMsg('周围未找到快递点，可切换城市或刷新定位')
  } catch (e) { toastMsg('网点加载失败：' + e.message) }
  finally { searching.value = false }
}

// 位置变化超过 500m 才重新搜索，避免频繁请求
function maybeReloadPois() {
  if (!lastSearchPos || haversine(lastSearchPos[0], lastSearchPos[1], pos.value[0], pos.value[1]) >= 0.5) {
    lastSearchPos = [pos.value[0], pos.value[1]]
    loadBranches()
  }
}

// ---------- 定位：高德精确定位 → 浏览器持续定位 → IP 兜底 → 城市中心 ----------
async function locate() {
  loc.value = { source: '定位中…', accuracy: 0, time: '' }
  let keyOk = false
  try {
    await loadAmap(); keyOk = true
  } catch { /* ignore */ }

  if (keyOk) {
    // 高德定位（HTTPS 下用 GPS / WiFi，PC 会回退 IP）
    const geo = new window.AMap.Geolocation({ enableHighAccuracy: true, timeout: 8000, noIpLocate: 0 })
    const ok = await new Promise(resolve => geo.getCurrentPosition((status, res) => {
      if (status === 'complete' && validCN(res.position.lng, res.position.lat)) {
        applyPos([res.position.lng, res.position.lat], res.locationType === 'GPS' ? 'GPS 定位' : '网络定位', res.accuracy)
        resolve(true)
      } else resolve(false)
    }))
    if (ok) { startWatch(); await loadBranches(); return }
  }
  await ipFallback()
}

// 浏览器原生持续定位：位置变化实时更新距离
function startWatch() {
  if (!navigator.geolocation) return
  if (watchId) navigator.geolocation.clearWatch(watchId)
  watchId = navigator.geolocation.watchPosition(
    (p) => {
      const lng = +p.coords.longitude.toFixed(6), lat = +p.coords.latitude.toFixed(6)
      // 原生定位是 WGS84，高德地图/网点坐标是 GCJ-02，需转换
      if (!validCN(lng, lat)) return
      const g = wgs2gcj(lng, lat)
      applyPos([+g[0].toFixed(6), +g[1].toFixed(6)], 'GPS 实时定位', p.coords.accuracy)
      refreshDistances()
      maybeReloadPois()
    },
    () => {},
    { enableHighAccuracy: true, maximumAge: 5000, timeout: 8000 },
  )
}
// WGS84 -> GCJ-02（与 coords.js 同算法）
function wgs2gcj(lng, lat) {
  const PI = Math.PI, A = 6378245, EE = 0.00669342162296594323
  const out = (l, a) => l < 72.004 || l > 137.8347 || a < 0.8293 || a > 55.8271
  if (out(lng, lat)) return [lng, lat]
  const tLat = (x, y) => { let r = -100 + 2*x + 3*y + .2*y*y + .1*x*y + .2*Math.sqrt(Math.abs(x)); r += (20*Math.sin(6*x*PI)+20*Math.sin(2*x*PI))*2/3; r += (20*Math.sin(y*PI)+40*Math.sin(y/3*PI))*2/3; r += (160*Math.sin(y/12*PI)+320*Math.sin(y*PI/30))*2/3; return r }
  const tLng = (x, y) => { let r = 300 + x + 2*y + .1*x*x + .1*x*y + .1*Math.sqrt(Math.abs(x)); r += (20*Math.sin(6*x*PI)+20*Math.sin(2*x*PI))*2/3; r += (20*Math.sin(x*PI)+40*Math.sin(x/3*PI))*2/3; r += (150*Math.sin(x/12*PI)+300*Math.sin(x/30*PI))*2/3; return r }
  let dLat = tLat(lng-105, lat-35), dLng = tLng(lng-105, lat-35)
  const rl = lat/180*PI; let m = Math.sin(rl); m = 1 - EE*m*m; const s = Math.sqrt(m)
  dLat = (dLat*180)/((A*(1-EE))/(m*s)*PI); dLng = (dLng*180)/(A/s*Math.cos(rl)*PI)
  return [lng+dLng, lat+dLat]
}

function applyPos([lng, lat], source, accuracy) {
  pos.value = [lng, lat]
  loc.value = { source, accuracy: Math.round(accuracy || 0), time: new Date().toLocaleTimeString('zh-CN', { hour12: false }) }
  geocodeCity(lng, lat)
  if (mapReady.value) { map.setCenter([lng, lat]); updateMeMarker() }
}

async function ipFallback() {
  try {
    const d = await api.get('/mobile/ip-locate')
    if (d.ok && validCN(d.lon, d.lat)) {
      applyPos([d.lon, d.lat], '网络 IP 定位', 0)
      if (d.city) city.value = d.city.replace(/市$/, '')
      toastMsg('已按网络定位到 ' + city.value)
    } else throw new Error('IP 定位不可用')
  } catch {
    applyPos(CITIES['杭州'], '默认位置（杭州）', 0)
    city.value = '杭州'
    toastMsg('定位失败，已使用默认城市中心，可手动切换')
  }
  await loadBranches()
}

// ---------- 地图 ----------
function initMap() {
  if (!window.AMap || map) return
  map = new window.AMap.Map('branch-map', { center: pos.value, zoom: 13, resizeEnable: true })
  mapReady.value = true
  updateMeMarker()
  renderMarkers()
}
function pin(color, glyph) {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="30" height="40" viewBox="0 0 30 40"><path d="M15 2C8 2 3 7 3 14c0 9 12 24 12 24s12-15 12-24C27 7 22 2 15 2z" fill="${color}" stroke="#fff" stroke-width="2"/><circle cx="15" cy="14" r="8" fill="#fff"/><text x="15" y="18" font-size="11" text-anchor="middle" fill="${color}">${glyph}</text></svg>`
  const A = window.AMap
  return new A.Icon({ size: new A.Size(30, 40), image: 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg), imageSize: new A.Size(30, 40), anchor: new A.Pixel(15, 40) })
}
function updateMeMarker() {
  if (!mapReady.value) return
  const A = window.AMap
  if (meMarker) meMarker.setPosition([pos.value[0], pos.value[1]])
  else { meMarker = new A.Marker({ position: [pos.value[0], pos.value[1]], icon: pin('#2563eb', '我'), title: '我的位置', zIndex: 999 }); map.add(meMarker) }
}
function renderMarkers() {
  if (!mapReady.value) return
  const A = window.AMap
  branchMarkers.forEach(m => map.remove(m)); branchMarkers = []
  list.value.forEach(b => {
    const isPoi = b.source === 'poi'
    const mk = new A.Marker({ position: [b.lon, b.lat], icon: pin(isPoi ? '#f59e0b' : '#dc2626', isPoi ? '递' : '网'), title: b.name })
    mk.on('click', () => { active.value = b; map.setCenter([b.lon, b.lat]) })
    map.add(mk); branchMarkers.push(mk)
  })
}

function navigate(b) {
  window.location.href = `https://uri.amap.com/navigation?to=${b.lon},${b.lat},${encodeURIComponent(b.name)}&mode=car&coordinate=gaode&callnative=0&src=zhiyun`
}
function toastMsg(msg) { toast.value = msg; setTimeout(() => toast.value = '', 2200) }

// ---------- 寄件 ----------
const showSend = ref(false)
const serviceType = ref(String(route.query.service || 'express'))
const serviceName = String(route.query.service || 'express') === 'logistics' ? '发物流' : '寄快递'
const form = ref({ receiver_name: '', receiver_phone: '', receiver_address: '', goods: serviceName, weight_kg: 1, pickup_type: 'door', urgency: 'normal' })
const sending = ref(false)
const hasCommon = ref(false)

// 首次进入先探测是否有常用寄件信息，有则显示"一键填入"
async function loadCommon() {
  const c = await getCommon('send')
  hasCommon.value = !!(c && (c.receiver_name || c.receiver_phone || c.receiver_address))
}
function fillCommon() {
  getCommon('send').then(c => {
    if (!c) { toastMsg('还没有常用寄件信息，请先填写一次'); return }
    form.value = {
      receiver_name: c.receiver_name || '', receiver_phone: c.receiver_phone || '',
      receiver_address: c.receiver_address || '', goods: c.goods || serviceName,
      weight_kg: c.weight_kg || 1,
    }
    toastMsg('已填入常用寄件信息')
  })
}
async function submitSend() {
  sending.value = true
  try {
    // 发货地=当前定位（逆地理编码出地址），收货地=填写地址（正地理编码出坐标）
    let senderAddress = '本人寄件（网点自送）'
    let dest = null
    try {
      const A = window.AMap
      if (A?.Geocoder && validCN(pos.value[0], pos.value[1])) {
        senderAddress = await new Promise(resolve =>
          new A.Geocoder().getLocation([pos.value[0], pos.value[1]], (s, r) =>
            resolve(r?.regeocode?.formattedAddress || senderAddress)))
      }
      dest = await geocode(form.value.receiver_address)
    } catch { /* 定位失败仍可寄件，后端按城市估算 */ }
    const payload = {
      ...form.value, sender_address: senderAddress, service_type: serviceType.value,
      origin_lng: pos.value[0], origin_lat: pos.value[1],
      dest_lng: dest?.lng, dest_lat: dest?.lat,
    }
    const data = await api.post('/mobile/send', payload)
    // 首次寄件记住收件信息，下次一键填充
    saveCommon('send', {
      receiver_name: form.value.receiver_name, receiver_phone: form.value.receiver_phone,
      receiver_address: form.value.receiver_address, goods: form.value.goods, weight_kg: form.value.weight_kg,
    }).then(() => { hasCommon.value = true })
    toastMsg(data.message); showSend.value = false
    form.value = { receiver_name: '', receiver_phone: '', receiver_address: '', goods: '', weight_kg: 1, pickup_type: 'door', urgency: 'normal' }
  } catch (e) { toastMsg(e.message) } finally { sending.value = false }
}

onMounted(async () => {
  await locate()
  if (window.AMap) initMap()
  else {
    const t = setInterval(() => { if (window.AMap) { clearInterval(t); initMap() } }, 300)
    setTimeout(() => clearInterval(t), 8000)
  }
  if (route.query.send) showSend.value = true
  loadCommon()
})
onBeforeUnmount(() => { if (watchId) navigator.geolocation.clearWatch(watchId) })
</script>

<template>
  <div class="page">
    <div class="hero">
      <h1>附近网点</h1>
      <p>实时定位 · 就近取件 / 寄快递</p>
      <SwitchBar :items="groupItems" active="/branches" />
    </div>

    <!-- 实时定位状态 -->
    <div class="card loc-card">
      <div class="loc-row">
        <span class="loc-icon">📍</span>
        <div class="loc-info">
          <b>{{ loc.source }}</b>
          <div class="muted">{{ loc.time ? `更新于 ${loc.time}` : '正在获取位置…' }}{{ loc.accuracy ? ` · 精度约 ${loc.accuracy} m` : '' }}</div>
        </div>
        <button class="reloc" @click="locate">刷新定位</button>
      </div>
      <div class="coords">📍 当前定位城市：<b>{{ cityName }}</b>　·　经度 {{ pos[0].toFixed(5) }}　纬度 {{ pos[1].toFixed(5) }}</div>
    </div>

    <!-- 地图 -->
    <div class="card map-card">
      <div id="branch-map" class="map"></div>
      <div class="map-tip">🔵 我的位置　🟠 周围快递点　🔴 自有网点　点标记查看详情</div>
    </div>

    <button class="primary send-btn" @click="showSend = true">📤 我要寄件</button>

    <!-- 附近快递点列表 -->
    <div class="sec">{{ cityName }}周围快递点（最近 4 个 · 实时更新）</div>
    <div v-if="searching" class="empty">正在搜索周围快递点…</div>
    <div v-else-if="!list.length" class="empty">周围未找到快递点，可切换城市或刷新定位</div>
    <div v-for="b in list" :key="b.id" class="card" :class="{ active: active?.id === b.id }" @click="active = b">
      <div class="b-head">
        <b>{{ b.name }}</b>
        <span class="dist">{{ fmtDist(b.distance_km) }}</span>
      </div>
      <div class="muted">{{ b.city }} · {{ b.address }}</div>
      <div class="muted">
        <span class="src-tag" :class="b.source === 'poi' ? 'poi' : 'own'">{{ b.source === 'poi' ? '地图搜索' : '自有网点' }}</span>
        ☎ {{ b.phone || '暂无电话' }}<template v-if="!b.source || b.source !== 'poi'"> · 编码 {{ b.code }}</template>
      </div>
      <div class="b-acts" v-if="active?.id === b.id">
        <a v-if="b.phone && /^[\d\-\s,;]+$/.test(b.phone)" class="mini-btn" :href="'tel:' + b.phone.replace(/[^\d]/g, '').split(',')[0]">📞 拨打电话</a>
        <button class="mini-btn primary-mini" @click.stop="navigate(b)">🧭 导航前往</button>
      </div>
    </div>

    <!-- 寄件表单 -->
    <div v-if="showSend" class="sheet-mask" @click.self="showSend = false">
      <div class="sheet">
        <h3>寄快递</h3>
        <p v-if="hasCommon" class="common-tip">已保存过上次寄件信息 <button @click="fillCommon">⚡ 一键填入</button></p>
        <p v-else class="common-tip muted">首次填写后会自动保存，下次可一键填入</p>
        <div class="row"><label>收件人姓名</label><input v-model="form.receiver_name" placeholder="收件人姓名" /></div>
        <div class="row"><label>收件人电话</label><input v-model="form.receiver_phone" placeholder="收件人电话" maxlength="11" inputmode="numeric" /></div>
        <div class="row"><label>收件地址</label><input v-model="form.receiver_address" placeholder="省市区 详细地址" /></div>
        <div class="row"><label>物品名称</label><input v-model="form.goods" placeholder="如：衣物 / 文件 / 数码产品" /></div>
        <div class="row"><label>重量 (kg)</label><input v-model="form.weight_kg" type="number" step="0.1" min="0.1" /></div>
        <div class="row"><label>取件方式</label>
          <div class="seg">
            <button type="button" :class="{ on: form.pickup_type === 'door' }" @click="form.pickup_type = 'door'">上门取件</button>
            <button type="button" :class="{ on: form.pickup_type === 'station' }" @click="form.pickup_type = 'station'">网点自送</button>
          </div>
        </div>
        <div class="row"><label>紧急程度</label>
          <div class="seg">
            <button type="button" :class="{ on: form.urgency === 'normal' }" @click="form.urgency = 'normal'">普通</button>
            <button type="button" :class="{ on: form.urgency === 'urgent' }" @click="form.urgency = 'urgent'">加急</button>
            <button type="button" :class="{ on: form.urgency === 'critical' }" @click="form.urgency = 'critical'">特急</button>
          </div>
        </div>
        <p class="common-tip muted">系统按紧急程度、距离、重量自动选顺丰或邮政，就近派司机上门。</p>
        <button class="primary" :disabled="sending" @click="submitSend">{{ sending ? '提交中…' : '确认下单' }}</button>
        <button class="ghost" @click="showSend = false">取消</button>
      </div>
    </div>

    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.loc-card { background: linear-gradient(135deg, #2563eb, #3b82f6); color: #fff; }
.loc-card .muted { color: rgba(255,255,255,.8); }
.loc-row { display: flex; align-items: center; gap: 10px; }
.loc-icon { font-size: 22px; }
.loc-info { flex: 1; }
.loc-info .muted { font-size: 11px; }
.reloc { background: rgba(255,255,255,.2); color: #fff; border-radius: 999px; padding: 6px 12px; font-size: 12px; }
.coords { font-size: 11px; opacity: .9; margin-top: 8px; }
.coords b { font-size: 13px; }
.map-card { padding: 8px; }
.map { width: 100%; height: 300px; border-radius: 10px; }
.map-tip { font-size: 11px; color: #9ca3af; text-align: center; padding-top: 6px; }
.send-btn { margin: 4px 0 12px; }
.sec { font-size: 13px; font-weight: 600; color: #374151; margin: 4px 0 8px; }
.b-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; }
.dist { color: #2563eb; font-size: 14px; font-weight: 700; }
.card.active { border: 1px solid #2563eb; }
.b-acts { display: flex; gap: 8px; margin-top: 10px; }
.mini-btn { flex: 1; text-align: center; padding: 8px; font-size: 12px; border-radius: 8px; background: #f3f4f6; color: #374151; }
.primary-mini { background: #2563eb; color: #fff; }
.src-tag { display: inline-block; font-size: 10px; padding: 1px 6px; border-radius: 4px; margin-right: 5px; }
.src-tag.poi { background: #fef3c7; color: #b45309; }
.src-tag.own { background: #fee2e2; color: #b91c1c; }
.ghost { width: 100%; height: 40px; border-radius: 20px; background: #f3f4f6; margin-top: 10px; }
.common-tip { font-size: 12px; color: #2563eb; background: #eff6ff; border-radius: 8px; padding: 7px 10px; margin-bottom: 12px; }
.common-tip.muted { color: #9ca3af; background: #f9fafb; }
.common-tip button { color: #fff; background: #2563eb; border-radius: 6px; padding: 3px 9px; font-size: 12px; margin-left: 6px; }
.seg { display: flex; gap: 8px; }
.seg button { flex: 1; height: 34px; border-radius: 8px; background: #f3f4f6; color: #6b7280; font-size: 13px; }
.seg button.on { background: #2563eb; color: #fff; }
</style>
