<script setup>
import { ref } from 'vue'
import { useRoute } from 'vue-router'
import api from '../api'

const route = useRoute()
const no = ref(String(route.query.no || ''))
const result = ref(null)
const error = ref('')
const loading = ref(false)

async function query() {
  if (!no.value.trim()) { error.value = '请输入运单号'; return }
  loading.value = true; error.value = ''; result.value = null
  try { result.value = await api.get('/benefits/track', { params: { no: no.value.trim() } }) }
  catch (e) { error.value = e.message } finally { loading.value = false }
}
if (no.value) query()
</script>

<template>
  <div class="page">
    <div class="hero">
      <h1>🔍 查快递</h1>
      <p>输入运单号，实时查看包裹位置</p>
    </div>
    <div class="card search" style="margin-top:-30px">
      <input v-model="no" placeholder="请输入运单号，如 WD2026..." @keyup.enter="query" />
      <button @click="query">{{ loading ? '查询中…' : '查询' }}</button>
    </div>
    <div v-if="error" class="card err">{{ error }}</div>

    <template v-if="result">
      <div class="card summary">
        <div class="top">
          <b>{{ result.order_no }}</b>
          <span class="badge">{{ result.status_label }}</span>
        </div>
        <div class="muted">{{ result.service }} · {{ result.goods }} · {{ result.created_at }}</div>
        <div class="route">
          <div><span>寄</span>{{ result.from }}</div>
          <div class="arrow">↓</div>
          <div><span>收</span>{{ result.to }} · {{ result.receiver }} {{ result.phone }}</div>
        </div>
        <div v-if="result.pickup_code" class="pickup">取件码：<b>{{ result.pickup_code }}</b></div>
      </div>

      <div class="sec-head"><b>物流轨迹</b><span class="muted">共 {{ result.tracks.length }} 条</span></div>
      <div class="card timeline">
        <div v-for="(t, i) in result.tracks" :key="i" class="track" :class="{ latest: i === 0 }">
          <div class="dot"></div>
          <div class="body">
            <b>{{ t.status }}</b>
            <div class="muted">{{ t.note }}</div>
            <div class="muted">{{ t.location }} · {{ t.time }}</div>
          </div>
        </div>
        <div v-if="!result.tracks.length" class="empty">暂无轨迹</div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.search { display: flex; gap: 8px; }
.search input { flex: 1; }
.search button { background: #2563eb; color: #fff; border-radius: 10px; padding: 0 18px; font-size: 14px; }
.err { color: #e11d48; text-align: center; }
.summary .top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
.badge { font-size: 12px; background: #eff6ff; color: #2563eb; padding: 3px 10px; border-radius: 999px; }
.route { margin-top: 12px; padding: 10px; background: #f8fafc; border-radius: 10px; font-size: 13px; line-height: 1.8; }
.route span { display: inline-block; width: 20px; height: 20px; line-height: 20px; text-align: center; border-radius: 6px; background: #2563eb; color: #fff; margin-right: 6px; font-size: 11px; }
.route .arrow { color: #9ca3af; padding-left: 6px; }
.pickup { margin-top: 10px; padding: 8px 10px; background: #fff7ed; color: #c2410c; border-radius: 8px; font-size: 13px; }
.sec-head { display: flex; justify-content: space-between; margin: 16px 2px 10px; }
.track { display: flex; gap: 12px; position: relative; padding: 0 0 18px 4px; }
.track::before { content: ''; position: absolute; left: 8px; top: 14px; bottom: 0; width: 1px; background: #e5e7eb; }
.track:last-child::before { display: none; }
.track .dot { width: 9px; height: 9px; border-radius: 50%; background: #cbd5e1; margin-top: 5px; flex-shrink: 0; z-index: 1; }
.track.latest .dot { background: #2563eb; box-shadow: 0 0 0 4px #eff6ff; }
.track .body { flex: 1; }
.track .body b { font-size: 14px; }
.track.latest .body b { color: #2563eb; }
</style>
