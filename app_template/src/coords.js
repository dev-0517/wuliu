// 坐标系互转：WGS84(GPS) / GCJ-02(高德腾讯) / BD-09(百度)
const PI = Math.PI
const A = 6378245.0
const EE = 0.00669342162296594323
const X_PI = PI * 3000.0 / 180.0

function outOfChina(lng, lat) {
  return lng < 72.004 || lng > 137.8347 || lat < 0.8293 || lat > 55.8271
}
function transformLat(x, y) {
  let ret = -100 + 2 * x + 3 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * Math.sqrt(Math.abs(x))
  ret += (20 * Math.sin(6 * x * PI) + 20 * Math.sin(2 * x * PI)) * 2 / 3
  ret += (20 * Math.sin(y * PI) + 40 * Math.sin(y / 3 * PI)) * 2 / 3
  ret += (160 * Math.sin(y / 12 * PI) + 320 * Math.sin(y * PI / 30)) * 2 / 3
  return ret
}
function transformLng(x, y) {
  let ret = 300 + x + 2 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * Math.sqrt(Math.abs(x))
  ret += (20 * Math.sin(6 * x * PI) + 20 * Math.sin(2 * x * PI)) * 2 / 3
  ret += (20 * Math.sin(x * PI) + 40 * Math.sin(x / 3 * PI)) * 2 / 3
  ret += (150 * Math.sin(x / 12 * PI) + 300 * Math.sin(x / 30 * PI)) * 2 / 3
  return ret
}
function wgs84ToGcj02(lng, lat) {
  if (outOfChina(lng, lat)) return [lng, lat]
  let dLat = transformLat(lng - 105, lat - 35)
  let dLng = transformLng(lng - 105, lat - 35)
  const radLat = lat / 180 * PI
  let magic = Math.sin(radLat)
  magic = 1 - EE * magic * magic
  const sqrtMagic = Math.sqrt(magic)
  dLat = (dLat * 180) / ((A * (1 - EE)) / (magic * sqrtMagic) * PI)
  dLng = (dLng * 180) / (A / sqrtMagic * Math.cos(radLat) * PI)
  return [lng + dLng, lat + dLat]
}
function gcj02ToWgs84(lng, lat) {
  if (outOfChina(lng, lat)) return [lng, lat]
  let wlng = lng, wlat = lat
  for (let i = 0; i < 3; i++) {
    const [glng, glat] = wgs84ToGcj02(wlng, wlat)
    wlng += lng - glng
    wlat += lat - glat
  }
  return [wlng, wlat]
}
function gcj02ToBd09(lng, lat) {
  const x = lng, y = lat
  const z = Math.sqrt(x * x + y * y) + 0.00002 * Math.sin(y * X_PI)
  const theta = Math.atan2(y, x) + 0.000003 * Math.cos(x * X_PI)
  return [z * Math.cos(theta) + 0.0065, z * Math.sin(theta) + 0.006]
}
function bd09ToGcj02(lng, lat) {
  const x = lng - 0.0065, y = lat - 0.006
  const z = Math.sqrt(x * x + y * y) - 0.00002 * Math.sin(y * X_PI)
  const theta = Math.atan2(y, x) - 0.000003 * Math.cos(x * X_PI)
  return [z * Math.cos(theta), z * Math.sin(theta)]
}

// from / to: 'WGS84' | 'GCJ02' | 'BD09'
export function convert(lng, lat, from, to) {
  let g = [lng, lat]
  if (from === 'WGS84') g = wgs84ToGcj02(lng, lat)
  else if (from === 'BD09') g = bd09ToGcj02(lng, lat)
  if (to === 'WGS84') return gcj02ToWgs84(g[0], g[1])
  if (to === 'BD09') return gcj02ToBd09(g[0], g[1])
  return g
}

export const SYSTEMS = [
  { value: 'WGS84', label: 'WGS84（GPS设备 / 国际地图）' },
  { value: 'GCJ02', label: 'GCJ-02（高德 / 腾讯）' },
  { value: 'BD09', label: 'BD-09（百度地图）' },
]
