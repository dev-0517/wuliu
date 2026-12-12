<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import api from '../api'
import { getCommon, saveCommon } from '../commonInfo'

const route = useRoute()
const mode = ref('no')   // no=按单号 / phone=按手机号（取常用）
const no = ref(String(route.query.no || ''))
const phone = ref('')
const result = ref(null)   // 按单号：单条详情
const parcelList = ref([]) // 按手机号：运单列表
const error = ref('')
const loading = ref(false)
const hasCommon = ref(false)

async function query() {
  if (mode.value === 'no') return queryByNo()
  if (!/^1\d{10}$/.test(phone.value.trim())) { error.value = '请输入 11 位手机号'; return }
  loading.value = true; error.value = ''; result.value = null; parcelList.value = []
  try {
    parcelList.value = await api.get('/benefits/track-by-phone', { params: { phone: phone.value.trim() } })
    // 取件手机号记住，下次一键填充
    saveCommon('pickup', { phone: phone.value.trim() }).then(() => { hasCommon.value = true })
    if (!parcelList.value.length) error.value = '该手机号下暂无运单'
  } catch (e) { error.value = e.message } finally { loading.value = false }
}

async function queryByNo() {
  if (!no.value.trim()) { error.value = '请输入运单号'; return }
  loading.value = true; error.value = ''; result.value = null; parcelList.value = []
  try { result.value = await api.get('/benefits/track', { params: { no: no.value.trim() } }) }
  catch (e) { error.value = e.message } finally { loading.value = false }
}

function fillCommon() {
  getCommon('pickup').then(c => {
    if (!c?.phone) { error.value = '还没有常用取件手机号，请先查询一次'; return }
    phone.value = c.phone
    mode.value = 'phone'
    query()
  })
}

onMounted(async () => {
  const c = await getCommon('pickup')
  hasCommon.value = !!c?.phone
  if (c?.phone && !no.value) { phone.value = c.phone; mode.value = 'phone'; query() }
  else if (no.value) query()
})
</script>

<template>
  <div class="page">
    <div class="hero">
      <h1>🔍 查快递</h1>
      <p>按单号查件，或一键填入手机号查我名下的包裹</p>
    </div>
    <div class="card search" style="margin-top:-30px">
      <div class="mode-row">
        <button :class="{ on: mode === 'no' }" @click="mode = 'no'; error = ''">按单号</button>
        <button :class="{ on: mode === 'phone' }" @click="mode = 'phone'; error = ''">按手机号</button>
      </div>
      <template v-if="mode === 'no'">
        <div class="input-row">
          <input v-model="no" placeholder="请输入运单号，如 WD2026..." @keyup.enter="query" />
          <button class="go" @click="query">{{ loading ? '查询中…' : '查询' }}</button>
        </div>
      </template>
      <template v-else>
        <div class="input-row">
          <input v-model="phone" placeholder="请输入收/寄件手机号" maxlength="11" inputmode="numeric" @keyup.enter="query" />
          <button class="go" @click="query">{{ loading ? '查询中…' : '查询' }}</button>
        </div>
        <button v-if="hasCommon" class="fill-btn" @click="fillCommon">⚡ 一键填入常用手机号</button>
        <p v-else class="tip muted">首次输入手机号查询后会自动记住，下次一键填入</p>
      </template>
    </div>
    <div v-if="error" class="card err">{{ error }}</div>

    <!-- 按单号：单条详情 -->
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

    <!-- 按手机号：运单列表 -->
    <template v-if="parcelList.length">
      <div class="sec-head"><b>我的包裹</b><span class="muted">共 {{ parcelList.length }} 件</span></div>
      <div v-for="p in parcelList" :key="p.order_no" class="card parcel">
        <div class="top">
          <b>{{ p.order_no }}</b>
          <span class="badge">{{ p.status_label }}</span>
        </div>
        <div class="muted">{{ p.goods }} · {{ p.created_at }}</div>
        <div class="muted">送往 {{ p.to }}</div>
        <div v-if="p.pickup_code" class="pickup">取件码：<b>{{ p.pickup_code }}</b></div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.mode-row { display: flex; gap: 6px; margin-bottom: 10px; }
.mode-row button { flex: 1; padding: 7px; border-radius: 8px; background: #f3f4f6; color: #64748b; font-size: 13px; }
.mode-row button.on { background: #2563eb; color: #fff; }
.input-row { display: flex; gap: 8px; }
.input-row input { flex: 1; }
.input-row .go { background: #2563eb; color: #fff; border-radius: 10px; padding: 0 18px; font-size: 14px; }
.fill-btn { width: 100%; margin-top: 10px; padding: 9px; border-radius: 9px; background: #eff6ff; color: #2563eb; font-size: 13px; }
.tip { font-size: 12px; text-align: center; margin-top: 10px; }
.err { color: #e11d48; text-align: center; }
.summary .top, .parcel .top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
.badge { font-size: 12px; background: #eff6ff; color: #2563eb; padding: 3px 10px; border-radius: 999px; }
.route { margin-top: 12px; padding: 10px; background: #f8fafc; border-radius: 10px; font-size: 13px; line-height: 1.8; }
.route span { display: inline-block; width: 20px; height: 20px; line-height: 20px; text-align: center; border-radius: 6px; background: #2563eb; color: #fff; margin-right: 6px; font-size: 11px; }
.route .arrow { color: #9ca3af; padding-left: 6px; }
.pickup { margin-top: 10px; padding: 8px 10px; background: #fff7ed; color: #c2410c; border-radius: 8px; font-size: 13px; }
.sec-head { display: flex; justify-content: space-between; margin: 16px 2px 10px; }
.parcel { margin-bottom: 10px; }
.track { display: flex; gap: 12px; position: relative; padding: 0 0 18px 4px; }
.track::before { content: ''; position: absolute; left: 8px; top: 14px; bottom: 0; width: 1px; background: #e5e7eb; }
.track:last-child::before { display: none; }
.track .dot { width: 9px; height: 9px; border-radius: 50%; background: #cbd5e1; margin-top: 5px; flex-shrink: 0; z-index: 1; }
.track.latest .dot { background: #2563eb; box-shadow: 0 0 0 4px #eff6ff; }
.track .body { flex: 1; }
.track .body b { font-size: 14px; }
.track.latest .body b { color: #2563eb; }
</style>
