<script setup>
import { onMounted, ref } from 'vue'
import api from '../api'

const overview = ref(null)
const errors = ref([])
const health = ref(null)
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    const [o, e, h] = await Promise.all([
      api.get('/monitor/overview'),
      api.get('/monitor/errors'),
      api.get('/health').catch(() => null),
    ])
    overview.value = o
    errors.value = e
    health.value = h
  } catch { /* 静默 */ } finally { loading.value = false }
}
onMounted(load)
</script>

<template>
  <div class="wrap">
    <div class="head"><h2>运营监控</h2><button @click="load">刷新</button></div>

    <div class="cards">
      <div v-for="(v, k) in (overview?.counts || {})" :key="k" class="stat">
        <span>{{ k }}</span><b>{{ v }}</b>
      </div>
    </div>

    <div class="card">
      <h3>服务状态</h3>
      <div class="kv">
        <span>健康检查</span><b :class="health?.status === 'ok' ? 'ok' : 'bad'">{{ health?.status || '未知' }}</b>
        <span>数据库</span><b :class="health?.db ? 'ok' : 'bad'">{{ health?.db ? '正常' : '异常' }}</b>
        <span>服务架构</span><b>{{ overview?.server || '—' }}</b>
        <span>存储</span><b>{{ overview?.db || '—' }}</b>
      </div>
    </div>

    <div class="card">
      <h3>错误日志（最近 {{ errors.length }} 条）</h3>
      <p v-if="!errors.length" class="empty">暂无错误日志，系统运行正常</p>
      <div v-for="e in errors" :key="e.id" class="err-item">
        <span class="lv">{{ e.level }}</span>
        <span class="src">{{ e.source }}</span>
        <span class="msg">{{ e.message }}</span>
        <span class="time">{{ e.time }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.wrap { max-width: 1000px; }
.head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
.head h2 { margin: 0; font-size: 18px; }
.head button { border: 1px solid var(--line); background: var(--panel); border-radius: 8px;
  padding: 7px 16px; cursor: pointer; font-size: 13px; }
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 12px; margin-bottom: 16px; }
.stat { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; padding: 16px; text-align: center; }
.stat span { display: block; font-size: 12px; color: var(--muted); }
.stat b { display: block; font-size: 26px; margin-top: 6px; color: var(--accent); }
.card { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; padding: 18px; margin-bottom: 14px; }
.card h3 { margin: 0 0 14px; font-size: 15px; }
.kv { display: grid; grid-template-columns: 120px 1fr; gap: 10px; font-size: 13px; }
.kv span { color: var(--muted); }
.kv .ok { color: #059669; }
.kv .bad { color: #dc2626; }
.empty { text-align: center; color: var(--muted); padding: 20px; font-size: 13px; }
.err-item { display: flex; gap: 10px; align-items: center; border-bottom: 1px solid var(--line);
  padding: 8px 0; font-size: 12px; }
.err-item .lv { color: #dc2626; font-weight: 600; min-width: 40px; }
.err-item .src { color: var(--accent); min-width: 90px; }
.err-item .msg { flex: 1; word-break: break-all; }
.err-item .time { color: var(--muted); white-space: nowrap; }
</style>
