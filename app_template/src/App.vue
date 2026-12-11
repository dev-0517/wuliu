<script setup>
import { useRoute } from 'vue-router'
import { computed, onMounted, onUnmounted, ref } from 'vue'
import api from './api'
import { connect, disconnect, onEvent, enableNotify } from './realtime'

const route = useRoute()
const unread = ref(0)
let unreadTimer = null
let offEvent = null
async function loadUnread() {
  try {
    const [rows, reqs, agent] = await Promise.all([
      api.get('/mobile/chat/conversations'),
      api.get('/mobile/chat/friend/requests'),
      api.get('/ai/agent/unread').catch(() => ({ unread: 0 })),
    ])
    // 未读消息 + 待处理好友申请 + 客服回复，都在消息 tab 上提示
    unread.value = rows.reduce((n, c) => n + (c.unread || 0), 0) + reqs.length + (agent.unread || 0)
  } catch { /* 未登录或网络异常时静默 */ }
}
onMounted(() => {
  loadUnread()
  unreadTimer = setInterval(loadUnread, 8000)  // WebSocket 为主，轮询降频兜底
  window.addEventListener('ai-read', loadUnread)
  // 实时事件：收到即刷新角标，并通知页面（聊天/客服/订单页据此拉取最新数据）
  offEvent = onEvent((p) => {
    if (['chat', 'agent', 'unread', 'notice'].includes(p.event)) loadUnread()
    window.dispatchEvent(new CustomEvent('realtime', { detail: p }))
  })
  if (localStorage.getItem('app_token')) {
    connect()
    enableNotify()  // 申请浏览器通知权限（用户拒绝则静默降级）
  }
})
onUnmounted(() => {
  clearInterval(unreadTimer)
  window.removeEventListener('ai-read', loadUnread)
  if (offEvent) offEvent()
  disconnect()
})
// 7 项合并为 5 项：消息(含AI助手)、网点(含商城)。组内子页用顶部切换条跳转，路由保持不变。
const tabs = [
  { path: '/', ico: '📦', label: '寄快递', match: ['/', '/order', '/my-orders'] },
  { path: '/track', ico: '🔍', label: '查快递', match: ['/track'] },
  { path: '/benefits', ico: '🎟️', label: '超值福利', match: ['/benefits', '/points', '/member'] },
  { path: '/branches', ico: '🏪', label: '生活服务', match: ['/branches', '/location', '/mall', '/cart', '/address-book', '/after-sale', '/analytics'] },
  { path: '/me', ico: '👤', label: '我的', match: ['/me', '/chat', '/ai'], badge: true },
]
function isOn(t) {
  if (t.path === '/') return route.path === '/' || t.match.slice(1).some(p => route.path.startsWith(p))
  return t.match.some(p => route.path.startsWith(p))
}
const showTab = computed(() => route.path !== '/login' && !route.path.startsWith('/order/'))
</script>

<template>
  <router-view />
  <nav v-if="showTab" class="tabbar">
    <router-link v-for="t in tabs" :key="t.path" :to="t.path" :class="{ on: isOn(t) }">
      <span class="tab-ico"><span class="ico">{{ t.ico }}</span>
        <i v-if="t.badge && unread" class="tab-badge">{{ unread > 99 ? '99+' : unread }}</i>
      </span>
      <span class="tab-label">{{ t.label }}</span>
    </router-link>
  </nav>
</template>

<style scoped>
.tab-ico { position: relative; display: block; }
.tab-label { display: block; }
.tab-badge {
  position: absolute; top: -6px; left: 58%;
  min-width: 17px; height: 17px; padding: 0 4px; box-sizing: border-box;
  background: #f5222d; color: #fff; border-radius: 9px;
  font-size: 10px; font-style: normal; line-height: 17px; text-align: center;
  box-shadow: 0 0 0 2px #fff;
}
</style>
