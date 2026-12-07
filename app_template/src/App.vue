<script setup>
import { useRoute } from 'vue-router'
import { computed, onMounted, onUnmounted, ref } from 'vue'
import api from './api'

const route = useRoute()
const unread = ref(0)
let unreadTimer = null
async function loadUnread() {
  try {
    const rows = await api.get('/mobile/chat/conversations')
    unread.value = rows.reduce((n, c) => n + (c.unread || 0), 0)
  } catch { /* 未登录或网络异常时静默 */ }
}
onMounted(() => { loadUnread(); unreadTimer = setInterval(loadUnread, 5000) })
onUnmounted(() => clearInterval(unreadTimer))
const tabs = [
  { path: '/', ico: '📦', label: '快递' },
  { path: '/chat', ico: '💬', label: '消息' },
  { path: '/ai', ico: '✦', label: 'AI助手' },
  { path: '/branches', ico: '🏪', label: '网点' },
  { path: '/mall', ico: '🛍️', label: '商城' },
  { path: '/me', ico: '👤', label: '我的' },
]
const showTab = computed(() => !['/login', '/order'].some(p => route.path.startsWith(p)))
</script>

<template>
  <router-view />
  <nav v-if="showTab" class="tabbar">
    <router-link v-for="t in tabs" :key="t.path" :to="t.path" :class="{ on: t.path === '/' ? route.path === '/' : route.path.startsWith(t.path) }">
      <span class="tab-ico"><span class="ico">{{ t.ico }}</span>
        <i v-if="t.path === '/chat' && unread" class="tab-badge">{{ unread > 99 ? '99+' : unread }}</i>
      </span>{{ t.label }}
    </router-link>
  </nav>
</template>

<style scoped>
.tab-ico { position: relative; display: inline-block; }
.tab-badge {
  position: absolute; top: -6px; right: -14px;
  min-width: 17px; height: 17px; padding: 0 4px; box-sizing: border-box;
  background: #f5222d; color: #fff; border-radius: 9px;
  font-size: 10px; font-style: normal; line-height: 17px; text-align: center;
  box-shadow: 0 0 0 2px #fff;
}
</style>
