// 高德地图加载 + 地址解析（坐标均为 GCJ-02，可直接用于高德地图）
import api from './api'

let loading = null

export function loadAmap() {
  if (window.AMap) return Promise.resolve(window.AMap)
  if (loading) return loading
  loading = api.get('/map/config').then(cfg => new Promise((resolve, reject) => {
    if (!cfg.key) return reject(new Error('未配置高德地图 Key'))
    window._AMapSecurityConfig = { securityJsCode: cfg.security_jscode }
    const s = document.createElement('script')
    s.src = `https://webapi.amap.com/maps?v=2.0&key=${encodeURIComponent(cfg.key)}&plugin=AMap.Geocoder,AMap.Driving,AMap.Traffic,AMap.Geolocation,AMap.PlaceSearch`
    s.onload = () => window.AMap ? resolve(window.AMap) : reject(new Error('高德地图加载失败'))
    s.onerror = () => reject(new Error('高德地图加载失败，请检查网络'))
    document.head.appendChild(s)
  })).catch(e => { loading = null; throw e })
  return loading
}

// 把中文地址解析成经纬度；解析失败返回 null，由调用方决定回退
export async function geocode(address) {
  if (!address) return null
  const A = await loadAmap()
  return new Promise(resolve => {
    new A.Geocoder().getLocation(address, (status, result) => {
      const g = status === 'complete' && result.geocodes?.[0]
      resolve(g ? { lng: g.location.lng, lat: g.location.lat, address: g.formatted_address || address } : null)
    })
  })
}
