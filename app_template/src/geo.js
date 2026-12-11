// 实时定位共享模块：GPS( WGS84→GCJ02 ) → 高德定位 → IP 兜底 → 上次位置/默认杭州
import api from './api'
import { loadAmap } from './amap'

const KEY = 'app_geo'
export function readLoc() { try { return JSON.parse(localStorage.getItem(KEY) || 'null') } catch { return null } }
export function saveLoc(v) { localStorage.setItem(KEY, JSON.stringify(v)) }
export function validCN(lng, lat) { return lng > 73 && lng < 136 && lat > 17 && lat < 54 }

// WGS84（浏览器原生 GPS）转 GCJ-02（高德/自有网点坐标）
export function wgs2gcj(lng, lat) {
  const PI = Math.PI, A = 6378245, EE = 0.00669342162296594323
  if (lng < 72.004 || lng > 137.8347 || lat < 0.8293 || lat > 55.8271) return [lng, lat]
  const tLat = (x, y) => { let r = -100 + 2 * x + 3 * y + .2 * y * y + .1 * x * y + .2 * Math.sqrt(Math.abs(x)); r += (20 * Math.sin(6 * x * PI) + 20 * Math.sin(2 * x * PI)) * 2 / 3; r += (20 * Math.sin(y * PI) + 40 * Math.sin(y / 3 * PI)) * 2 / 3; r += (160 * Math.sin(y / 12 * PI) + 320 * Math.sin(y * PI / 30)) * 2 / 3; return r }
  const tLng = (x, y) => { let r = 300 + x + 2 * y + .1 * x * x + .1 * x * y + .1 * Math.sqrt(Math.abs(x)); r += (20 * Math.sin(6 * x * PI) + 20 * Math.sin(2 * x * PI)) * 2 / 3; r += (20 * Math.sin(x * PI) + 40 * Math.sin(x / 3 * PI)) * 2 / 3; r += (150 * Math.sin(x / 12 * PI) + 300 * Math.sin(x / 30 * PI)) * 2 / 3; return r }
  let dLat = tLat(lng - 105, lat - 35), dLng = tLng(lng - 105, lat - 35)
  const rl = lat / 180 * PI; let m = Math.sin(rl); m = 1 - EE * m * m; const s = Math.sqrt(m)
  dLat = (dLat * 180) / ((A * (1 - EE)) / (m * s) * PI); dLng = (dLng * 180) / (A / s * Math.cos(rl) * PI)
  return [lng + dLng, lat + dLat]
}

// 获取一次实时位置（返回 GCJ-02）
export async function getPosition() {
  // 1. 浏览器原生 GPS（最精确，需 HTTPS + 用户授权）
  if (navigator.geolocation) {
    const p = await new Promise(res => navigator.geolocation.getCurrentPosition(
      c => res({ lng: c.coords.longitude, lat: c.coords.latitude, accuracy: c.coords.accuracy }),
      () => res(null), { enableHighAccuracy: true, timeout: 8000, maximumAge: 5000 }))
    if (p && validCN(p.lng, p.lat)) {
      const [lng, lat] = wgs2gcj(p.lng, p.lat)
      return { lng: +lng.toFixed(6), lat: +lat.toFixed(6), accuracy: Math.round(p.accuracy || 0), source: 'GPS 实时定位' }
    }
  }
  // 2. 高德定位（HTTPS 下 GPS/WiFi，PC 回退 IP）
  try {
    const A = await loadAmap()
    const r = await new Promise(res => new A.Geolocation({ enableHighAccuracy: true, timeout: 8000, noIpLocate: 0 })
      .getCurrentPosition((s, d) => res(s === 'complete' && validCN(d.position.lng, d.position.lat)
        ? { lng: d.position.lng, lat: d.position.lat, accuracy: d.accuracy, source: d.locationType === 'GPS' ? '高精度定位' : '网络定位' }
        : null)))
    if (r) return r
  } catch { /* 继续兜底 */ }
  // 3. 服务端 IP 城市级定位（无需浏览器授权）
  try {
    const d = await api.get('/mobile/ip-locate')
    if (d.ok && validCN(d.lon, d.lat)) return { lng: d.lon, lat: d.lat, city: d.city, accuracy: 0, source: '网络 IP 定位' }
  } catch { /* 继续兜底 */ }
  // 4. 上次成功定位 / 默认杭州
  const saved = readLoc()
  if (saved && validCN(saved.lng, saved.lat)) return { ...saved, source: '上次定位' }
  return { lng: 120.15, lat: 30.28, accuracy: 0, source: '默认城市（杭州）' }
}

// 持续监听位置变化，返回取消监听函数
export function watchPosition(cb) {
  if (!navigator.geolocation) return () => {}
  const id = navigator.geolocation.watchPosition(
    p => {
      if (!validCN(p.coords.longitude, p.coords.latitude)) return
      const [lng, lat] = wgs2gcj(p.coords.longitude, p.coords.latitude)
      cb({ lng: +lng.toFixed(6), lat: +lat.toFixed(6), accuracy: Math.round(p.coords.accuracy || 0), source: 'GPS 实时定位' })
    },
    () => {}, { enableHighAccuracy: true, maximumAge: 5000, timeout: 8000 })
  return () => navigator.geolocation.clearWatch(id)
}

// 逆地理编码：实时坐标 → 城市 / 区县 / 详细地址
export async function reverseCity(lng, lat) {
  try {
    const A = await loadAmap()
    return await new Promise(res => new A.Geocoder().getAddress([lng, lat], (s, r) => {
      const ac = r?.regeocode?.addressComponent
      res(s === 'complete' && ac ? {
        city: (ac.city || ac.province || '').replace(/市$/, ''),
        district: ac.district || '', address: r.regeocode.formattedAddress || '',
      } : null)
    }))
  } catch { return null }
}

// 蓝牙：Web Bluetooth 需在用户点击事件里调用；Android Chrome 会在蓝牙关闭时弹出系统开启提示
export async function requestBluetooth() {
  if (!navigator.bluetooth) return false
  try { await navigator.bluetooth.requestDevice({ acceptAllDevices: true }); return true } catch { return false }
}
