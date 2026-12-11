<script setup>
import { onMounted, ref } from 'vue'
import api from '../api'
import TrendChart from '../components/TrendChart.vue'
import Donut from '../components/Donut.vue'
import Rank from '../components/Rank.vue'

const days = ref(14)
const mine = ref(null)
const summary = ref('')
const summaryLoading = ref(false)
const error = ref('')
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    // 只请求当前用户自己的数据，不请求平台运营数据
    mine.value = await api.get('/analytics/mine', { params: { days: days.value } })
    error.value = ''
  } catch (e) {
    error.value = e.message || '加载失败'
  } finally {
    loading.value = false
  }
}

async function genSummary() {
  summaryLoading.value = true
  summary.value = ''
  try {
    const r = await api.post('/analytics/summary',
      { scope: 'mine' }, { timeout: 120000 })
    summary.value = r.answer
  } catch (e) {
    summary.value = `生成失败：${e.message}`
  } finally {
    summaryLoading.value = false
  }
}

async function exportMine(kind) {
  try {
    const blob = await api.get('/analytics/export', {
      params: { kind, scope: 'mine', days: days.value }, responseType: 'blob',
    })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${kind}_我的_${days.value}天.csv`
    a.click()
    URL.revokeObjectURL(url)
  } catch (e) { /* 导出失败静默 */ }
}

function esc(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}
function md(text) {
  let html = '', list = false, table = false
  for (const raw of String(text).split('\n')) {
    const line = raw.trim()
    if (!line) {
      if (list) html += '</ul>', list = false
      if (table) html += '</tbody></table>', table = false
      continue
    }
    if (/^#{1,6}\s/.test(line)) {
      if (list) html += '</ul>', list = false
      if (table) html += '</tbody></table>', table = false
      html += `<h4>${esc(line.replace(/^#{1,6}\s*/, ''))}</h4>`
    } else if (/^[-*]\s+/.test(line)) {
      if (table) html += '</tbody></table>', table = false
      if (!list) html += '<ul>', list = true
      html += `<li>${esc(line.replace(/^[-*]\s+/, '')).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')}</li>`
    } else {
      if (list) html += '</ul>', list = false
      if (table) html += '</tbody></table>', table = false
      html += `<p>${esc(line).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')}</p>`
    }
  }
  if (list) html += '</ul>'
  return html
}

onMounted(load)
</script>

<template>
  <div class="page analysis">
    <header class="hero">
      <div class="hero-ico">◔</div>
      <div class="hero-text">
        <h1>我的数据分析</h1>
        <p>只看自己的快递与消费，数据说话</p>
      </div>
    </header>

    <div class="tools card">
      <select v-model.number="days" @change="load">
        <option :value="7">近 7 天</option>
        <option :value="14">近 14 天</option>
        <option :value="30">近 30 天</option>
        <option :value="90">近 90 天</option>
      </select>
      <button @click="load" :disabled="loading">{{ loading ? '加载中' : '刷新' }}</button>
      <button @click="exportMine('orders')">导出运单</button>
      <button @click="exportMine('pays')">导出支付</button>
    </div>

    <div v-if="error" class="err">{{ error }}</div>

    <!-- 全部为当前用户可见的个人数据 -->
    <template v-if="mine">
      <div class="kpis">
        <div v-for="k in ['我的运单','运输中','已签收','我的支付','花费合计','本期花费','待支付','总重量kg']" :key="k" class="kpi">
          <span>{{ k }}</span><b>{{ mine.kpi[k] }}<i v-if="k === '花费合计' || k === '本期花费'">元</i><i v-if="k === '总重量kg'">kg</i></b>
        </div>
      </div>

      <div class="card">
        <div class="t">运单与消费趋势 <small>近 {{ days }} 天</small></div>
        <TrendChart :trend="mine.trend" />
      </div>

      <div class="card">
        <div class="t">环比上期 <small>本期 {{ days }} 天 vs 上一等长周期</small></div>
        <div class="cmp">
          <div><span>我的运单</span><b>{{ mine.comparison.orders.cur }}</b><small>上期 {{ mine.comparison.orders.prev }}</small></div>
          <div><span>消费金额</span><b>¥{{ mine.comparison.amount.cur }}</b><small>上期 ¥{{ mine.comparison.amount.prev }}</small></div>
        </div>
      </div>

      <div class="card">
        <div class="t">我的运单状态</div>
        <Donut :items="mine.order_status" />
      </div>

      <div class="card">
        <div class="t">常买商品 TOP</div>
        <Rank :items="mine.goods_rank" />
      </div>

      <div class="card duo">
        <div><div class="t">支付状态</div><Donut :items="mine.pay_status" :small="true" /></div>
        <div><div class="t">支付方式</div><Donut :items="mine.methods" :small="true" /></div>
      </div>

      <div class="card">
        <div class="t">最近运单</div>
        <div v-for="(o, i) in mine.recent_orders" :key="i" class="mini-row">
          <span class="no">{{ o.no }}</span>
          <span class="grow">{{ o.goods }} → {{ o.to }}</span>
          <b>{{ o.status }}</b>
          <small>{{ o.time }}</small>
        </div>
        <div v-if="!mine.recent_orders.length" class="muted">暂无运单</div>
      </div>

      <div class="card">
        <div class="t">最近支付</div>
        <div v-for="(p, i) in mine.recent_pays" :key="i" class="mini-row">
          <span class="no">{{ p.no }}</span>
          <span class="grow">{{ p.method }}</span>
          <b>¥{{ p.amount }}</b>
          <small>{{ p.status }} · {{ p.time }}</small>
        </div>
        <div v-if="!mine.recent_pays.length" class="muted">暂无支付记录</div>
      </div>
    </template>

    <div class="card ai-card">
      <button class="m-btn" :disabled="summaryLoading" @click="genSummary">
        {{ summaryLoading ? 'AI 正在分析我的数据…' : 'AI 生成我的数据分析' }}
      </button>
      <div v-if="summary" class="md" v-html="md(summary)"></div>
    </div>
  </div>
</template>

<style scoped>
.hero { display: flex; align-items: center; gap: 12px; }
.hero-ico { font-size: 28px; }
.tools { display: flex; gap: 8px; padding: 10px; }
.tools select { flex: 1; }
.tools button { width: auto; padding: 0 16px; background: #2563eb; color: #fff; border-color: #2563eb; }
.err { background: #fee2e2; color: #b91c1c; padding: 10px; border-radius: 10px; margin-bottom: 12px; font-size: 12px; }
.kpis { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; margin-bottom: 12px; }
.kpi { background: #fff; border-radius: 12px; padding: 12px; box-shadow: 0 2px 10px rgba(31,41,55,.06); display: flex; flex-direction: column; gap: 4px; }
.kpi span { color: #9ca3af; font-size: 11px; }
.kpi b { font-size: 19px; color: #2563eb; }
.kpi i { font-size: 10px; font-style: normal; color: #9ca3af; margin-left: 2px; }
.t { font-size: 14px; font-weight: 600; margin-bottom: 10px; }
.t small { color: #9ca3af; font-size: 11px; font-weight: 400; margin-left: 6px; }
.duo > div { min-width: 0; margin-bottom: 12px; }
.duo > div:last-child { margin-bottom: 0; }
.mini-row { display: flex; align-items: center; gap: 6px; padding: 8px 0; border-bottom: 1px solid #f3f4f6; font-size: 12px; }
.mini-row .no { font-family: ui-monospace, monospace; color: #6b7280; flex-shrink: 0; }
.mini-row .grow { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mini-row b { color: #2563eb; flex-shrink: 0; }
.mini-row small { color: #9ca3af; flex-shrink: 0; font-size: 10px; }
.cmp { display: flex; gap: 10px; }
.cmp > div { flex: 1; background: #f8faff; border-radius: 10px; padding: 12px; display: flex; flex-direction: column; gap: 3px; }
.cmp span { color: #9ca3af; font-size: 11px; }
.cmp b { font-size: 20px; color: #2563eb; }
.cmp small { color: #9ca3af; font-size: 10px; }
.ai-card .m-btn { width: 100%; }
.md { margin-top: 12px; font-size: 13px; line-height: 1.7; }
.md h4 { font-size: 14px; color: #2563eb; margin: 10px 0 5px; }
.md p { margin: 4px 0; }
.md ul { padding-left: 18px; }
</style>
