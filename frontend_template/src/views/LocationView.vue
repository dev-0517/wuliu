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
    s.src = `https://webapi.amap.com/maps?v=2.0&key=${encodeURIComponent(key)}&plugin=AMap.Geocoder,AMap.Geolocation`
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

// 地址 -> 经纬度
function searchAddress() {
  if (!addrQuery.value.trim()) { err.value = '请输入地址'; return }
  err.value = ''
  geocoder.getLocation(addrQuery.value.trim(), (status, res) => {
    if (status === 'complete' && res.geocodes?.length) {
      const loc = res.geocodes[0].location
      setPoint(loc.lng, loc.lat, res.geocodes[0].formattedAddress)
      result.value = `「${addrQuery.value.trim()}」→ 经度 ${loc.lng.toFixed(6)}，纬度 ${loc.lat.toFixed(6)}`
    } else err.value = '未找到该地址，请换个关键词'
  })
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
