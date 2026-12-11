<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api'

const router = useRouter()
const list = ref([])
const unread = ref(0)
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    const d = await api.get('/notifications')
    list.value = d.items || []
    unread.value = d.unread || 0
  } catch { /* 静默 */ } finally { loading.value = false }
}

function open(n) {
  if (!n.is_read) {
    api.post('/notifications/read', { id: n.id }).then(() => { n.is_read = 1; unread.value = Math.max(0, unread.value - 1) }).catch(() => {})
  }
  if (n.order_id) router.push(`/order/${n.order_id}`)
}

function readAll() {
  api.post('/notifications/read', {}).then(() => { list.value.forEach(n => { n.is_read = 1 }); unread.value = 0 }).catch(() => {})
}

onMounted(load)
</script>

<template>
  <div class="page">
    <header class="hero">
      <h1>消息通知</h1>
      <p>运单进度 · 客服回复 · 系统消息</p>
    </header>
    <div class="bar">
      <span>{{ unread ? unread + ' 条未读' : '全部已读' }}</span>
      <button v-if="unread" @click="readAll">全部标为已读</button>
    </div>
    <div v-if="!list.length && !loading" class="empty">暂无通知，有运单更新会第一时间告诉你</div>
    <div v-for="n in list" :key="n.id" class="item" :class="{ unread: !n.is_read }" @click="open(n)">
      <div class="ico">{{ n.type === 'agent' ? '🎧' : n.type === 'order' ? '📦' : '📢' }}</div>
      <div class="body">
        <div class="t"><b>{{ n.title }}</b><span>{{ n.time }}</span></div>
        <p>{{ n.content }}</p>
      </div>
      <i v-if="!n.is_read" class="dot"></i>
    </div>
  </div>
</template>

<style scoped>
.bar { display: flex; justify-content: space-between; align-items: center; margin: 10px 12px; font-size: 12px; color: #6b7280; }
.bar button { border: none; background: #eef2ff; color: #4f46e5; border-radius: 12px; padding: 5px 10px; font-size: 12px; }
.empty { text-align: center; color: #9ca3af; font-size: 13px; padding: 50px 20px; }
.item { display: flex; gap: 10px; align-items: flex-start; margin: 0 12px 8px; padding: 12px; background: #fff; border-radius: 12px; box-shadow: 0 1px 4px rgba(0,0,0,.04); }
.item.unread { background: #f5f7ff; }
.item .ico { font-size: 20px; }
.item .body { flex: 1; min-width: 0; }
.item .t { display: flex; justify-content: space-between; gap: 8px; }
.item .t b { font-size: 14px; }
.item .t span { font-size: 11px; color: #9ca3af; white-space: nowrap; }
.item p { margin: 5px 0 0; font-size: 12px; color: #6b7280; line-height: 1.5; }
.item .dot { width: 8px; height: 8px; border-radius: 50%; background: #f5222d; margin-top: 6px; }
</style>
