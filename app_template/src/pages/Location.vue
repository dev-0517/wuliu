<script setup>
import { onMounted, ref } from 'vue'
import api from '../api'
import { convert, SYSTEMS } from '../coords'

const err = ref('')
const ready = ref(false)
const point = ref(null)
const addrQuery = ref('')
const coordQuery = ref('')
const coordSys = ref('GCJ02')
const result = ref('')
const tab = ref('addr')   // addr | coord | locate | convert
const convInput = ref('')
const convSys = ref('WGS84')
const convResult = ref(null)
let map = null
let geocoder = null
let geolocation = null

onMounted(async () => {
  try {
    const cfg = await api.get('/map/config')
    if (!cfg.key) { err.value = '未配置地图 Key'; return }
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
    s.onerror = () => reject(new Error('高德地图加载失败'))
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
  map.clearMap()
  new A.Marker({ position: [lng, lat], title: '选点' }).setMap(map)
  map.setCenter([lng, lat])
  if (!address) geocoder.getAddress([lng, lat], (s, res) => {
    if (s === 'complete' && res.regeocode) point.value.address = res.regeocode.formattedAddress
  })
}

function searchAddress() {
  if (!addrQuery.value.trim()) { err.value = '请输入地址'; return }
  err.value = ''
  geocoder.getLocation(addrQuery.value.trim(), (status, res) => {
    if (status === 'complete' && res.geocodes?.length) {
      const loc = res.geocodes[0].location
      setPoint(loc.lng, loc.lat, res.geocodes[0].formattedAddress)
      result.value = `${loc.lng.toFixed(6)}, ${loc.lat.toFixed(6)}`
    } else err.value = '未找到该地址'
  })
}

function reverseCoord() {
  const parts = coordQuery.value.split(/[,，\s]+/).map(Number).filter(n => !isNaN(n))
  if (parts.length < 2) { err.value = '请输入经度和纬度'; return }
  const [lng, lat] = parts
  const [gLng, gLat] = convert(lng, lat, coordSys.value, 'GCJ02')
  err.value = ''
  geocoder.getAddress([gLng, gLat], (status, res) => {
    if (status === 'complete' && res.regeocode) {
      setPoint(gLng, gLat, res.regeocode.formattedAddress)
      result.value = res.regeocode.formattedAddress
    } else err.value = '该坐标未匹配到地址'
  })
}

function locateMe() {
  err.value = ''
  geolocation.getCurrentPosition((status, res) => {
    if (status === 'complete' && res.position) {
      const { lng, lat } = res.position
      setPoint(lng, lat)
      result.value = `${lng.toFixed(6)}, ${lat.toFixed(6)}`
    } else err.value = '定位失败，请允许定位权限'
  })
}

function doConvert() {
  const parts = convInput.value.split(/[,，\s]+/).map(Number).filter(n => !isNaN(n))
  if (parts.length < 2) { err.value = '请输入经度和纬度'; return }
  const [lng, lat] = parts
  const w = convert(lng, lat, convSys.value, 'WGS84')
  const g = convert(lng, lat, convSys.value, 'GCJ02')
  const b = convert(lng, lat, convSys.value, 'BD09')
  convResult.value = {
    'WGS84 (GPS)': `${w[0].toFixed(6)}, ${w[1].toFixed(6)}`,
    'GCJ-02 (高德)': `${g[0].toFixed(6)}, ${g[1].toFixed(6)}`,
    'BD-09 (百度)': `${b[0].toFixed(6)}, ${b[1].toFixed(6)}`,
  }
  err.value = ''
}
</script>

<template>
  <div class="page">
    <div class="hero">
      <h1>📍 定位系统</h1>
      <p>地址与经纬度互查 · 地图选点 · 当前位置 · 坐标转换</p>
    </div>

    <div class="card map-card">
      <div id="loc-map" class="map"></div>
      <div v-if="!ready && !err" class="muted" style="padding: 8px">地图加载中…</div>
    </div>

    <div v-if="point" class="card point-card">
      <b>当前选点</b>
      <div>经度：{{ point.lng }}　纬度：{{ point.lat }}（高德坐标）</div>
      <div class="muted">地址：{{ point.address || '解析中…' }}</div>
    </div>

    <div class="card">
      <div class="tabs">
        <button v-for="t in [{k:'addr',n:'地址查坐标'},{k:'coord',n:'坐标查地址'},{k:'locate',n:'我的位置'},{k:'convert',n:'坐标转换'}]"
                :key="t.k" :class="{ on: tab === t.k }" @click="tab = t.k">{{ t.n }}</button>
      </div>

      <div v-if="tab === 'addr'" class="pane">
        <p class="hint">输入地址查出经纬度，并标注在地图上</p>
        <input v-model="addrQuery" placeholder="例如：合肥市庐阳区长江中路" @keyup.enter="searchAddress" />
        <button class="btn" @click="searchAddress">查询经纬度</button>
      </div>

      <div v-if="tab === 'coord'" class="pane">
        <p class="hint">输入坐标反查地址，先选坐标来源</p>
        <select v-model="coordSys"><option v-for="s in SYSTEMS" :key="s.value" :value="s.value">{{ s.label }}</option></select>
        <input v-model="coordQuery" placeholder="经度, 纬度，如 117.285650, 31.861570" @keyup.enter="reverseCoord" />
        <button class="btn" @click="reverseCoord">查询地址</button>
      </div>

      <div v-if="tab === 'locate'" class="pane">
        <p class="hint">获取你当前所在的经纬度（需允许定位权限）</p>
        <button class="btn" @click="locateMe">📍 定位我的位置</button>
      </div>

      <div v-if="tab === 'convert'" class="pane">
        <p class="hint">GPS / 高德 / 百度坐标互转</p>
        <select v-model="convSys"><option v-for="s in SYSTEMS" :key="s.value" :value="s.value">{{ s.label }}</option></select>
        <input v-model="convInput" placeholder="输入经度, 纬度" @keyup.enter="doConvert" />
        <button class="btn" @click="doConvert">转换</button>
        <div v-if="convResult" class="conv-out">
          <div v-for="(v, k) in convResult" :key="k"><b>{{ k }}</b>：{{ v }}</div>
        </div>
      </div>

      <p v-if="err" class="err">{{ err }}</p>
      <div v-if="result && tab !== 'convert'" class="result">结果：{{ result }}</div>
    </div>

    <div class="card tip">
      <b>使用说明</b>
      <div>· 直接在地图上点一下，即可拿到该点经纬度和地址</div>
      <div>· 手机 GPS 是 WGS84，高德地图是 GCJ-02，百度是 BD-09，不同坐标系需先转换</div>
    </div>
  </div>
</template>

<style scoped>
.map-card { padding: 8px; }
.map { width: 100%; height: 300px; border-radius: 10px; }
.point-card, .result { font-size: 13px; line-height: 1.9; }
.point-card { background: #eff6ff; }
.tabs { display: flex; gap: 4px; margin-bottom: 12px; }
.tabs button { flex: 1; padding: 8px 2px; font-size: 12px; background: #f3f4f6; color: #4b5563; border-radius: 8px; }
.tabs button.on { background: #2563eb; color: #fff; }
.pane input, .pane select { margin-bottom: 10px; }
.btn { width: 100%; padding: 11px; background: #2563eb; color: #fff; border-radius: 10px; font-size: 14px; }
.hint { color: #9ca3af; font-size: 12px; margin-bottom: 8px; }
.conv-out { margin-top: 10px; padding: 10px; background: #f8faff; border-radius: 8px; font-size: 12px; line-height: 1.9; }
.err { color: #dc2626; font-size: 13px; margin-top: 8px; }
.result { margin-top: 10px; padding-top: 10px; border-top: 1px solid #e5e7eb; }
.tip { font-size: 12px; color: #6b7280; line-height: 1.9; }
</style>
