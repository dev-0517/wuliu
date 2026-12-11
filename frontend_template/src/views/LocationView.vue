<script setup>
import { onMounted, ref } from 'vue'
import api from '../api'
import { convert, SYSTEMS } from '../coords'

const err = ref('')
const ready = ref(false)
const point = ref(null)          // 当前选点 { lng, lat, address }
const addrQuery = ref('')
const coordQuery = ref('')
const coordSys = ref('GCJ02')
const result = ref('')
let map = null
let geocoder = null
let geolocation = null

onMounted(async () => {
  try {
    const cfg = await api.get('/map/config')
    if (!cfg.key) { err.value = '未配置地图 Key，请在后端 .env 设置 AMAP_KEY'; return }
    await loadAmap(cfg.key, cfg.security_jscode)
    initMap()
    ready.value = true
  } catch (e) { err.value = e.message }
})

function loadAmap(key, code) {
  if (window.AMap) return Promise.resolve()
  window._AMapSecurityConfig = { securityJsCode: code }
  return new Promise((resolve, reject) => {
    const s = document.createElement('script')
    s.src = `https://webapi.amap.com/maps?v=2.0&key=${encodeURIComponent(key)}&plugin=AMap.Geocoder,AMap.Geolocation,AMap.PlaceSearch`
    s.onload = () => (window.AMap ? resolve() : reject(new Error('高德地图加载失败')))
    s.onerror = () => reject(new Error('高德地图加载失败，请检查网络'))
    document.head.appendChild(s)
  })
}

function initMap() {
  const A = window.AMap
  map = new A.Map('loc-map', { center: [117.28, 31.86], zoom: 12, resizeEnable: true })
  geocoder = new A.Geocoder()
  geolocation = new A.Geolocation({ enableHighAccuracy: true, timeout: 10000, showButton: false })
  map.on('click', (e) => setPoint(e.lnglat.lng, e.lnglat.lat))
}

function setPoint(lng, lat, address = '') {
  const A = window.AMap
  point.value = { lng: +lng.toFixed(6), lat: +lat.toFixed(6), address }
  const p = [lng, lat]
  if (!map.getCenter || true) {
    map.clearMap()
    new A.Marker({ position: p, title: '选点', label: { content: '选点', direction: 'top' } }).setMap(map)
    map.setCenter(p)
  }
  if (!address) {
    geocoder.getAddress(p, (status, res) => {
      if (status === 'complete' && res.regeocode) point.value.address = res.regeocode.formattedAddress
    })
  }
}

// 地址 -> 经纬度：地理编码 + POI 搜索多级兜底（学校/园区等兴趣点用 POI 更准）
function geocodeOnce(text, city) {
  return new Promise(resolve => {
    new window.AMap.Geocoder({ city: city || '', citylimit: false }).getLocation(text, (status, res) => {
      const g = status === 'complete' && res.geocodes?.[0]
      resolve(g?.location ? { lng: g.location.lng, lat: g.location.lat, address: g.formattedAddress || text } : null)
    })
  })
}

function poiOnce(text, city, citylimit = true) {
  return new Promise(resolve => {
    new window.AMap.PlaceSearch({ city: city || '', citylimit, pageSize: 5, extensions: 'base' })
      .search(text, (status, res) => {
        const p = status === 'complete' && res.poiList?.pois?.[0]
        resolve(p?.location ? { lng: p.location.lng, lat: p.location.lat, address: p.address || p.name, name: p.name } : null)
      })
  })
}

// 拆出多个查询词：完整地址 → 去掉省市前缀 → 区以下部分 → 末尾兴趣点
function addressVariants(q, city) {
  const list = [q]
  const noCity = city ? q.replace(new RegExp('.*?' + city + '市'), '') : ''
  if (noCity && noCity !== q) list.push(noCity)
  const afterDistrict = q.replace(/^.*?[区县]/, '')
  if (afterDistrict && afterDistrict !== q) list.push(afterDistrict)
  if (q.length > 6) list.push(q.slice(-6))
  // 容错：“河北科技大学 / 学院”等后缀写错时用短词再搜
  list.push(q.replace(/(大学|学院)$/, ''))
  if (afterDistrict.length > 4) list.push(afterDistrict.slice(0, 4))
  return [...new Set(list.filter(Boolean))]
}

function applyFound(found, from) {
  setPoint(found.lng, found.lat, found.address)
  result.value = `「${addrQuery.value.trim()}」→ 经度 ${found.lng.toFixed(6)}，纬度 ${found.lat.toFixed(6)}（${from}）`
}

async function searchAddress() {
  const q = addrQuery.value.trim()
  if (!q) { err.value = '请输入地址'; return }
  err.value = ''
  const city = (q.match(/([\u4e00-\u9fa5]{2,6})市/) || [])[1] || ''
  const variants = addressVariants(q, city)

  // 先按完整地址做结构化地理编码
  const full = await geocodeOnce(q, city)
  if (full) { applyFound(full, '地址解析'); return }

  // 再用 POI 搜索：学校、园区、车站这类名称定位更精确
  for (const v of variants) {
    const found = await poiOnce(v, city)
    if (found) { applyFound(found, `地点搜索：${found.name || v}`); return }
  }
  // 城市写错或名称有误时，放开城市限制再搜一次
  for (const v of variants) {
    const found = await poiOnce(v, '', false)
    if (found) { applyFound(found, `地点搜索（不限城市）：${found.name || v}`); return }
  }
  // 最后用缩短后的地址再试地理编码
  for (const v of variants.slice(1)) {
    const found = await geocodeOnce(v, city)
    if (found) { applyFound(found, '简化地址解析'); return }
  }
  err.value = '未找到该地址，请尝试更短的关键词（如“河北科技大学”）'
}

// 经纬度 -> 地址
function reverseCoord() {
  const m = coordQuery.value.match(/-?\d+(\.\d+)?/)
  const parts = coordQuery.value.split(/[,，\s]+/).map(Number).filter(n => !isNaN(n))
  if (parts.length < 2) { err.value = '请输入经度和纬度，如 117.285650, 31.861570'; return }
  let [lng, lat] = parts
  const [gLng, gLat] = convert(lng, lat, coordSys.value, 'GCJ02')
  err.value = ''
  geocoder.getAddress([gLng, gLat], (status, res) => {
    if (status === 'complete' && res.regeocode) {
      const addr = res.regeocode.formattedAddress
      result.value = `坐标（${coordSys.value}）${lng}, ${lat} → ${addr}`
      setPoint(gLng, gLat, addr)
    } else err.value = '该坐标未匹配到地址'
  })
}

// 当前位置
function locateMe() {
  err.value = ''
  geolocation.getCurrentPosition((status, res) => {
    if (status === 'complete' && res.position) {
      const { lng, lat } = res.position
      setPoint(lng, lat)
      result.value = `当前位置：经度 ${lng.toFixed(6)}，纬度 ${lat.toFixed(6)}（GCJ-02）`
    } else err.value = '定位失败：请允许定位权限，或检查网络'
  })
}

// 坐标系转换
function doConvert() {
  const parts = convInput.value.split(/[,，\s]+/).map(Number).filter(n => !isNaN(n))
  if (parts.length < 2) { err.value = '请输入经度和纬度'; return }
  const [lng, lat] = parts
  const w = convert(lng, lat, convSys.value, 'WGS84')
  const g = convert(lng, lat, convSys.value, 'GCJ02')
  const b = convert(lng, lat, convSys.value, 'BD09')
  convResult.value = {
    WGS84: `${w[0].toFixed(6)}, ${w[1].toFixed(6)}`,
    GCJ02: `${g[0].toFixed(6)}, ${g[1].toFixed(6)}`,
    BD09: `${b[0].toFixed(6)}, ${b[1].toFixed(6)}`,
  }
  err.value = ''
}
const convInput = ref('')
const convSys = ref('WGS84')
const convResult = ref(null)
</script>

<template>
  <div>
    <div class="page-head">
      <h3>定位系统</h3>
      <span class="muted" style="font-size: 13px">地址与经纬度互查、地图选点、当前位置、坐标系转换</span>
    </div>
    <p v-if="err" class="err">{{ err }}</p>

    <div id="loc-map" class="map"></div>
    <div v-if="!ready && !err" class="muted" style="padding: 10px 0">地图加载中…</div>

    <div v-if="point" class="panel point-card">
      <b>当前选点</b>
      <div>经度（GCJ-02）：{{ point.lng }}　纬度：{{ point.lat }}</div>
      <div class="muted">地址：{{ point.address || '解析中…' }}</div>
    </div>

    <div class="grid">
      <div class="panel">
        <div class="box-title">① 地址查经纬度</div>
        <p class="hint">输入城市、道路或完整地址，查到坐标并标注到地图</p>
        <input v-model="addrQuery" placeholder="例如：合肥市庐阳区长江中路" @keyup.enter="searchAddress" />
        <button class="primary" @click="searchAddress">查询</button>
      </div>

      <div class="panel">
        <div class="box-title">② 经纬度查地址</div>
        <p class="hint">输入坐标反查地址，先选坐标来源</p>
        <select v-model="coordSys"><option v-for="s in SYSTEMS" :key="s.value" :value="s.value">{{ s.label }}</option></select>
        <input v-model="coordQuery" placeholder="例如：117.285650, 31.861570" @keyup.enter="reverseCoord" />
        <button class="primary" @click="reverseCoord">查询</button>
      </div>

      <div class="panel">
        <div class="box-title">③ 获取当前位置</div>
        <p class="hint">用浏览器定位你当前所在位置（手机 / 电脑需允许定位权限）</p>
        <button class="primary" @click="locateMe">📍 定位我的位置</button>
      </div>

      <div class="panel">
        <div class="box-title">④ 坐标系转换</div>
        <p class="hint">GPS、高德、百度坐标互转（高德地图使用 GCJ-02）</p>
        <select v-model="convSys"><option v-for="s in SYSTEMS" :key="s.value" :value="s.value">{{ s.label }}</option></select>
        <input v-model="convInput" placeholder="输入待转换的经度, 纬度" @keyup.enter="doConvert" />
        <button class="primary" @click="doConvert">转换</button>
        <div v-if="convResult" class="conv-out">
          <div v-for="(v, k) in convResult" :key="k"><b>{{ k }}</b>：{{ v }}</div>
        </div>
      </div>
    </div>

    <div v-if="result" class="panel result-card">查询结果：{{ result }}</div>
    <div class="panel tip-card">
      <b>地图选点</b>：直接在上方地图点击任意位置，即可拿到该点的经纬度与地址。<br />
      <b>坐标系说明</b>：手机 GPS 是 WGS84；高德 / 腾讯地图是 GCJ-02；百度地图是 BD-09。不同坐标系不能直接混用，需先转换。
    </div>
  </div>
</template>

<style scoped>
.map { width: 100%; height: 360px; border-radius: 10px; border: 1px solid var(--line, #d9dee6); }
.grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; margin-top: 12px; }
.box-title { font-weight: 700; font-size: 14px; margin-bottom: 4px; }
.hint { font-size: 12px; color: var(--muted, #6b7280); margin: 0 0 8px; }
.panel input, .panel select { width: 100%; margin-bottom: 8px; padding: 7px 10px; border: 1px solid var(--line, #d9dee6); border-radius: 6px; font-size: 13px; }
.point-card, .result-card, .tip-card { margin-top: 12px; font-size: 13px; line-height: 1.9; }
.conv-out { margin-top: 8px; padding: 8px 10px; background: var(--accent-tint, #f8faff); border-radius: 6px; font-size: 12px; }
.err { color: #dc2626; font-size: 13px; padding: 8px 0; }
@media (max-width: 820px) { .grid { grid-template-columns: 1fr; } }
</style>
