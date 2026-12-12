import api from './api'

// 常用信息（寄件 send / 取件 pickup）：后端按登录用户存储，本地缓存兜底加速
// 首次填写后保存，后续一键填充。
const CACHE_KEY = 'app_common_info'

function readCache() {
  try { return JSON.parse(localStorage.getItem(CACHE_KEY) || '{}') || {} } catch { return {} }
}
function writeCache(all) {
  localStorage.setItem(CACHE_KEY, JSON.stringify(all))
}

// 读取某类常用信息：优先本地缓存，后台静默同步最新值
export async function getCommon(kind) {
  const local = readCache()[kind] || null
  try {
    const data = await api.get('/mobile/common-info')
    const all = { ...readCache(), send: data.send || null, pickup: data.pickup || null }
    writeCache(all)
    return all[kind] || local
  } catch {
    return local
  }
}

// 保存某类常用信息：本地立即写入，后台异步持久化（失败不影响本次使用）
export async function saveCommon(kind, data) {
  const all = { ...readCache(), [kind]: data }
  writeCache(all)
  try { await api.post('/mobile/common-info', { kind, data }) } catch { /* 离线时仅存本地 */ }
  return data
}
