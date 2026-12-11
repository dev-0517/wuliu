<script setup>
import { onMounted, ref } from 'vue'
import api from '../api'
import TrendChart from '../components/TrendChart.vue'
import BarTrend from '../components/BarTrend.vue'
import Donut from '../components/Donut.vue'
import Rank from '../components/Rank.vue'
import OrderTable from '../components/OrderTable.vue'

const days = ref(14)
const data = ref(null)
const tab = ref('overview')
const summary = ref('')
const summaryLoading = ref(false)
const error = ref('')
const loading = ref(false)

const TABS = [
  { key: 'overview', label: '总览' },
  { key: 'orders', label: '运单' },
  { key: 'finance', label: '收支' },
  { key: 'capacity', label: '运力' },
  { key: 'users', label: '用户' },
  { key: 'goods', label: '商品' },
  { key: 'customer', label: '客户价值' },
  { key: 'compare', label: '周期对比' },
  { key: 'alerts', label: '异常预警' },
]

async function load() {
  loading.value = true
  try {
    data.value = await api.get('/analytics/overview', { params: { days: days.value } })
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
    const r = await api.post('/analytics/summary', { scope: 'platform' }, { timeout: 120000 })
    summary.value = r.answer
  } catch (e) {
    summary.value = `生成失败：${e.message}`
  } finally {
    summaryLoading.value = false
  }
}

async function exportCsv(kind) {
  try {
    const blob = await api.get(`/analytics/export`, {
      params: { kind, scope: 'platform', days: days.value }, responseType: 'blob',
    })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${kind}_${days.value}天.csv`
    a.click()
    URL.revokeObjectURL(url)
  } catch (e) {
    alert('导出失败：' + (e.message || '未知错误'))
  }
}

function pctClass(v) { return v > 0 ? 'up' : v < 0 ? 'down' : '' }

function esc(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}
function md(text) {
  let html = '', list = false, table = false
  for (const raw of String(text).split('\n')) {
    const line = raw.trim()
    if (!line) { if (list) html += '</ul>', list = false; if (table) html += '</tbody></table>', table = false; continue }
    if (/^#{1,6}\s/.test(line)) {
      if (list) html += '</ul>', list = false
      if (table) html += '</tbody></table>', table = false
      html += `<h4>${esc(line.replace(/^#{1,6}\s*/, ''))}</h4>`
    } else if (/^[-*]\s+/.test(line)) {
      if (table) html += '</tbody></table>', table = false
      if (!list) html += '<ul>', list = true
      html += `<li>${esc(line.replace(/^[-*]\s+/, '')).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')}</li>`
    } else if (/^\|.+\|/.test(line)) {
      if (list) html += '</ul>', list = false
      const cells = line.split('|').slice(1, -1).map(c => c.trim())
      if (cells.every(c => /^:?-{2,}:?$/.test(c))) continue
      if (!table) html += '<div class="tbl"><table><tbody>', table = true
      html += '<tr>' + cells.map(c => `<td>${esc(c)}</td>`).join('') + '</tr>'
    } else {
      if (list) html += '</ul>', list = false
      if (table) html += '</tbody></table>', table = false
      html += `<p>${esc(line).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')}</p>`
    }
  }
  if (list) html += '</ul>'
  if (table) html += '</tbody></table>'
  return html
}

onMounted(load)
</script>

<template>
  <div class="analytics">
    <div class="head">
      <div>
        <h2>数据分析中心</h2>
        <p class="muted">基于平台全部真实数据，按维度查看、对比与生成分析结论</p>
      </div>
      <div class="tools">
        <select v-model.number="days" @change="load">
          <option :value="7">近 7 天</option>
          <option :value="14">近 14 天</option>
          <option :value="30">近 30 天</option>
          <option :value="90">近 90 天</option>
        </select>
        <button class="btn" @click="load" :disabled="loading">{{ loading ? '加载中…' : '刷新' }}</button>
        <button class="btn" @click="exportCsv('orders')">导出运单</button>
        <button class="btn" @click="exportCsv('pays')">导出支付</button>
        <button class="btn primary" @click="genSummary" :disabled="summaryLoading">
          {{ summaryLoading ? 'AI 分析中…' : 'AI 生成分析总结' }}
        </button>
      </div>
    </div>

    <div v-if="error" class="err">数据加载失败：{{ error }}</div>

    <div v-if="summary" class="panel summary">
      <div class="panel-title">AI 分析总结 <span class="muted">由通义千问读取全站实时数据生成</span></div>
      <div class="md" v-html="md(summary)"></div>
    </div>

    <div v-if="data" class="tabs">
      <button v-for="t in TABS" :key="t.key" :class="{ on: tab === t.key }" @click="tab = t.key">{{ t.label }}</button>
    </div>

    <div v-if="data">
      <!-- ============ 总览 ============ -->
      <template v-if="tab === 'overview'">
        <div class="kpis">
          <div v-for="k in ['总运单','本期新增','完成率','取消率','支付总额','已批准金额','用户总数','车辆利用率','平均评分']"
               :key="k" class="kpi">
            <span>{{ k }}</span>
            <b>{{ data.kpi[k] }}<i v-if="['完成率','取消率','车辆利用率'].includes(k)">%</i><i v-if="k === '支付总额' || k === '已批准金额'">元</i></b>
          </div>
        </div>
        <div class="grid-2">
          <div class="panel">
            <div class="panel-title">运单与收入趋势 <span class="muted">近 {{ days }} 天 · 北京时间</span></div>
            <TrendChart :trend="data.trend" />
          </div>
          <div class="panel">
            <div class="panel-title">运单状态占比 <span class="muted">全部运单</span></div>
            <Donut :items="data.order_status" />
          </div>
          <div class="panel">
            <div class="panel-title">销量 TOP5 <span class="muted">按运单中商品出现次数</span></div>
            <Rank :items="data.goods_rank.slice(0, 5)" value-key="orders" />
          </div>
          <div class="panel">
            <div class="panel-title">支付渠道与审核方式</div>
            <div class="mini-donuts">
              <div><span class="muted">支付方式</span><Donut :items="data.pay_methods" :small="true" /></div>
              <div><span class="muted">审核来源</span><Donut :items="data.review_sources" :small="true" /></div>
            </div>
          </div>
          <div class="panel wide">
            <div class="panel-title">最近运单 <span class="muted">最新 12 笔</span></div>
            <OrderTable :rows="data.recent_orders" />
          </div>
        </div>
      </template>

      <!-- ============ 运单 ============ -->
      <template v-else-if="tab === 'orders'">
        <div class="kpis">
          <div v-for="k in ['总运单','本期新增','总重量kg','完成率','取消率']" :key="k" class="kpi">
            <span>{{ k }}</span><b>{{ data.kpi[k] }}<i v-if="k.endsWith('率')">%</i><i v-if="k === '总重量kg'">kg</i></b>
          </div>
        </div>
        <div class="grid-2">
          <div class="panel">
            <div class="panel-title">每日新增运单 <span class="muted">近 {{ days }} 天</span></div>
            <BarTrend :labels="data.trend.labels" :values="data.trend.orders" unit="单" />
          </div>
          <div class="panel">
            <div class="panel-title">状态分布明细</div>
            <div class="rows">
              <div v-for="s in data.order_status" :key="s.key" class="row">
                <span>{{ s.label }}</span>
                <div class="track"><i :style="{ width: s.value / (data.kpi['总运单'] || 1) * 100 + '%' }"></i></div>
                <b>{{ s.value }}</b>
              </div>
            </div>
          </div>
          <div class="panel">
            <div class="panel-title">取消原因拆分 <span class="muted">共 {{ data.kpi['取消率'] }}% 取消</span></div>
            <Rank :items="data.cancel_reasons" />
          </div>
          <div class="panel">
            <div class="panel-title">全部运单明细 <span class="muted">含收货地址（请勿外传）</span></div>
            <OrderTable :rows="data.recent_orders" />
          </div>
        </div>
      </template>

      <!-- ============ 收支 ============ -->
      <template v-else-if="tab === 'finance'">
        <div class="kpis">
          <div v-for="k in ['支付笔数','支付总额','已批准金额','客单价','待审核']" :key="k" class="kpi">
            <span>{{ k }}</span><b>{{ data.kpi[k] }}<i v-if="['支付总额','已批准金额','客单价'].includes(k)">元</i></b>
          </div>
        </div>
        <div class="grid-2">
          <div class="panel wide">
            <div class="panel-title">每日收款金额 <span class="muted">近 {{ days }} 天 · 单位元</span></div>
            <BarTrend :labels="data.trend.labels" :values="data.trend.amounts" unit="元" />
          </div>
          <div class="panel"><div class="panel-title">支付状态</div><Donut :items="data.pay_status" :small="true" /></div>
          <div class="panel"><div class="panel-title">金额区间分布</div><Donut :items="data.amount_bands" :small="true" /></div>
          <div class="panel"><div class="panel-title">审核来源 <span class="muted">自动审核上线后逐步增加</span></div><Donut :items="data.review_sources" :small="true" /></div>
          <div class="panel">
            <div class="panel-title">最近支付明细</div>
            <table class="tbl-static">
              <thead><tr><th>单号</th><th>金额</th><th>方式</th><th>状态</th><th>审核</th><th>日期</th></tr></thead>
              <tbody>
                <tr v-for="(p, i) in data.recent_pays" :key="i">
                  <td class="mono">{{ p.no }}</td><td>¥{{ p.amount }}</td><td>{{ p.method }}</td>
                  <td>{{ p.status }}</td><td>{{ p.source }}</td><td>{{ p.time }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>

      <!-- ============ 运力 ============ -->
      <template v-else-if="tab === 'capacity'">
        <div class="kpis">
          <div v-for="k in ['司机总数','空闲司机','车辆总数','在途车辆','车辆利用率']" :key="k" class="kpi">
            <span>{{ k }}</span><b>{{ data.kpi[k] }}<i v-if="k === '车辆利用率'">%</i></b>
          </div>
        </div>
        <div class="grid-2">
          <div class="panel">
            <div class="panel-title">司机接单排行</div>
            <Rank :items="data.driver_rank.map(x => ({ label: x.name + ' · ' + x.status, value: x.orders }))" />
          </div>
          <div class="panel">
            <div class="panel-title">车辆承运排行</div>
            <Rank :items="data.vehicle_rank.map(x => ({ label: x.name + ' · ' + x.status, value: x.orders }))" />
          </div>
          <div class="panel">
            <div class="panel-title">网点货量排行</div>
            <Rank :items="data.branch_rank.map(x => ({ label: x.name, value: x.orders }))" />
          </div>
          <div class="panel">
            <div class="panel-title">运力健康度</div>
            <div class="note">
              <p>空闲司机 <b>{{ data.kpi['空闲司机'] }}</b> 名、在途车辆 <b>{{ data.kpi['在途车辆'] }}</b> 辆。</p>
              <p>审核通过后系统会优先分配空闲司机和车辆；全部占用时会取非休息/非维修资源继续接单。</p>
              <p>若长期没有签收单，运力只进不出，建议及时安排签收或补充车辆。</p>
            </div>
          </div>
        </div>
      </template>

      <!-- ============ 用户 ============ -->
      <template v-else-if="tab === 'users'">
        <div class="kpis">
          <div v-for="k in ['用户总数','APP用户','后台账号','停用账号','绑号用户']" :key="k" class="kpi">
            <span>{{ k }}</span><b>{{ data.kpi[k] }}</b>
          </div>
        </div>
        <div class="grid-2">
          <div class="panel">
            <div class="panel-title">每日新增账号 <span class="muted">近 {{ days }} 天</span></div>
            <BarTrend :labels="data.user_trend.labels" :values="data.user_trend.values" unit="人" />
          </div>
          <div class="panel">
            <div class="panel-title">账号类型占比</div><Donut :items="data.user_types" :small="true" />
            <div class="note"><p>APP 用户与后台账号按 account_type 分开管理；手机号注册自动绑定手机号，黑名单用户无法登录。</p></div>
          </div>
          <div class="panel">
            <div class="panel-title">用户评分分布</div>
            <Donut :items="data.review_rating.length ? data.review_rating : [{ label: '暂无评价', value: 1 }]" :small="true" />
          </div>
        </div>
      </template>

      <!-- ============ 商品 ============ -->
      <template v-else-if="tab === 'goods'">
        <div class="kpis">
          <div v-for="k in ['商品数','上架商品','商品销售总额','售出商品数','支付笔数','客单价']" :key="k" class="kpi">
            <span>{{ k }}</span><b>{{ data.kpi[k] }}<i v-if="k === '客单价' || k === '商品销售总额'">元</i></b>
          </div>
        </div>
        <div v-if="data.goods_summary" class="panel sales-summary">
          <div class="sales-head">
            <span>商品销售总额（所有商品卖出金额合计）</span>
            <b>¥{{ data.goods_summary.total }}</b>
          </div>
          <div class="sales-meta">
            售出 {{ data.goods_summary.sold_orders }} 单 · {{ data.goods_summary.kinds }} 款商品产生销量 · 在售 {{ data.goods_summary.on_sale }} 款
          </div>
          <p class="sales-note">{{ data.goods_summary.note }}</p>
          <div class="sales-top">
            <span v-for="(g, i) in data.goods_summary.top" :key="i" class="sales-chip">
              TOP{{ i + 1 }} {{ g.name }} ¥{{ g.amount }}（{{ g.pct }}%）
            </span>
          </div>
        </div>
        <div class="grid-2">
          <div class="panel wide">
            <div class="panel-title">商品销量与预估销售额</div>
            <table class="tbl-static">
              <thead><tr><th>商品</th><th>运单数</th><th>预估销售额</th></tr></thead>
              <tbody>
                <tr v-for="(g, i) in data.goods_rank" :key="i">
                  <td>{{ g.name }}</td><td>{{ g.orders }}</td><td>¥{{ g.amount }}</td>
                </tr>
              </tbody>
            </table>
            <div class="note"><p>销售额按「订单备注中的商品ID → 当前商品价格」估算，不包含运费与优惠；下架商品仍计入历史销量。</p></div>
          </div>
          <div class="panel">
            <div class="panel-title">销量排行</div><Rank :items="data.goods_rank" value-key="orders" />
          </div>
        </div>
      </template>

      <!-- ============ 客户价值 ============ -->
      <template v-else-if="tab === 'customer'">
        <div class="kpis">
          <div v-for="k in ['用户总数','绑号用户','支付笔数','客单价']" :key="k" class="kpi">
            <span>{{ k }}</span><b>{{ data.kpi[k] }}<i v-if="k === '客单价'">元</i></b>
          </div>
          <div class="kpi"><span>复购率</span><b>{{ data.customer_value.repeat_rate }}<i>%</i></b></div>
        </div>
        <div class="grid-2">
          <div class="panel">
            <div class="panel-title">客户分层 <span class="muted">RFM 简化模型</span></div>
            <Donut :items="data.customer_value.segments" />
            <div class="note"><p>高价值：消费≥100 或支付≥3 次；活跃：有运单/支付；沉睡：14 天以上未活跃；未下单：注册后无运单。</p></div>
          </div>
          <div class="panel">
            <div class="panel-title">客户价值明细 <span class="muted">按消费金额排序</span></div>
            <table class="tbl-static">
              <thead><tr><th>客户</th><th>运单</th><th>支付</th><th>消费额</th><th>分层</th></tr></thead>
              <tbody>
                <tr v-for="(c, i) in data.customer_value.top" :key="i">
                  <td class="mono">{{ c.name }}</td><td>{{ c.orders }}</td><td>{{ c.pay }}</td>
                  <td>¥{{ c.amount }}</td><td>{{ c.segment }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>

      <!-- ============ 周期对比 ============ -->
      <template v-else-if="tab === 'compare'">
        <div class="kpis">
          <div v-for="b in data.comparison.bars" :key="b.label" class="kpi">
            <span>{{ b.label }} · 本期 / 上期</span>
            <b>{{ b.cur }} <i>/ {{ b.prev }}</i></b>
          </div>
        </div>
        <div class="grid-2">
          <div class="panel">
            <div class="panel-title">环比变化 <span class="muted">本期 vs 上一等长周期</span></div>
            <div class="rows">
              <div v-for="b in data.comparison.bars" :key="b.label" class="row">
                <span style="width:110px">{{ b.label }}</span>
                <div class="track"><i :style="{ width: Math.min(Math.abs(b.cur) / Math.max(b.cur, b.prev, 1) * 100, 100) + '%' }"></i></div>
                <b :class="pctClass(b.cur - b.prev)">{{ b.cur >= b.prev ? '+' : '' }}{{ b.cur - b.prev }}</b>
              </div>
            </div>
            <div class="note"><p>对比口径：本期为近 {{ days }} 天，上期为之前等长的 {{ days }} 天，均按北京时间统计。</p></div>
          </div>
          <div class="panel">
            <div class="panel-title">核心指标涨跌幅</div>
            <table class="tbl-static">
              <thead><tr><th>指标</th><th>本期</th><th>上期</th><th>环比</th></tr></thead>
              <tbody>
                <tr><td>订单数</td><td>{{ data.comparison.orders.cur }}</td><td>{{ data.comparison.orders.prev }}</td>
                  <td :class="pctClass(data.comparison.orders.pct)">{{ data.comparison.orders.pct >= 0 ? '+' : '' }}{{ data.comparison.orders.pct }}%</td></tr>
                <tr><td>收入(元)</td><td>{{ data.comparison.amount.cur }}</td><td>{{ data.comparison.amount.prev }}</td>
                  <td :class="pctClass(data.comparison.amount.pct)">{{ data.comparison.amount.pct >= 0 ? '+' : '' }}{{ data.comparison.amount.pct }}%</td></tr>
                <tr><td>新增用户</td><td>{{ data.comparison.users.cur }}</td><td>{{ data.comparison.users.prev }}</td>
                  <td :class="pctClass(data.comparison.users.pct)">{{ data.comparison.users.pct >= 0 ? '+' : '' }}{{ data.comparison.users.pct }}%</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>

      <!-- ============ 异常预警 ============ -->
      <template v-else-if="tab === 'alerts'">
        <div class="kpis">
          <div class="kpi"><span>预警总数</span><b>{{ data.alerts.count }}</b></div>
          <div class="kpi"><span>高优先级</span><b>{{ data.alerts.high }}</b></div>
          <div class="kpi"><span>取消率</span><b>{{ data.kpi['取消率'] }}<i>%</i></b></div>
          <div class="kpi"><span>待审核</span><b>{{ data.kpi['待审核'] }}</b></div>
        </div>
        <div class="panel">
          <div class="panel-title">需要处理的事项 <span class="muted">按优先级排序，系统自动巡检生成</span></div>
          <div class="alerts">
            <div v-for="(a, i) in data.alerts.items" :key="i" class="alert" :class="a.level">
              <span class="badge">{{ a.level === 'high' ? '高' : a.level === 'medium' ? '中' : '低' }}</span>
              <div><b>{{ a.title }}</b><p>{{ a.detail }}</p></div>
            </div>
          </div>
        </div>
      </template>
    </div>

    <div class="foot muted">数据来自生产库实时查询；运单时间按 UTC 存储、显示时统一 +8 小时；车辆位置为按进度估算，不是真实 GPS。</div>
  </div>
</template>

<style scoped>
.analytics { max-width: 1180px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 14px; margin-bottom: 14px; }
.head h2 { font-size: 18px; margin: 0 0 3px; }
.tools { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.tools select { padding: 7px 10px; border: 1px solid var(--line); border-radius: 8px; background: #fff; }
.btn { padding: 7px 14px; border: 1px solid var(--line); border-radius: 8px; background: #fff; color: var(--text); }
.btn.primary { background: var(--accent); color: #fff; border-color: var(--accent); }
.btn:disabled { opacity: .6; }
.err { background: #fee2e2; color: #b91c1c; padding: 10px 14px; border-radius: 8px; margin-bottom: 12px; }
.panel { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; padding: 16px; box-shadow: 0 2px 8px rgba(15,23,42,.04); }
.panel-title { font-weight: 600; font-size: 14px; margin-bottom: 12px; display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
.summary { margin-bottom: 14px; max-height: 420px; overflow: auto; }
.tabs { display: flex; gap: 6px; margin: 14px 0; flex-wrap: wrap; }
.tabs button { padding: 7px 16px; border: 1px solid var(--line); border-radius: 999px; background: #fff; color: var(--muted); }
.tabs button.on { background: var(--accent-soft); border-color: var(--accent); color: var(--accent); }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 10px; margin-bottom: 14px; }
.kpi { background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; display: flex; flex-direction: column; gap: 5px; }
.kpi span { color: var(--muted); font-size: 12px; }
.kpi b { font-size: 20px; color: var(--accent); }
.kpi i { font-size: 11px; font-style: normal; margin-left: 2px; color: var(--muted); }
.grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.grid-2 .wide { grid-column: 1 / -1; }
.rows { display: flex; flex-direction: column; gap: 8px; }
.row { display: flex; align-items: center; gap: 10px; font-size: 13px; }
.row > span:first-child { width: 90px; color: #374151; }
.track { flex: 1; height: 9px; background: #eef2f7; border-radius: 5px; overflow: hidden; }
.track i { display: block; height: 100%; background: var(--accent); border-radius: 5px; }
.row b { width: 48px; text-align: right; }
.mini-donuts { display: flex; gap: 20px; flex-wrap: wrap; }
.mini-donuts > div { flex: 1; min-width: 200px; }
.note { margin-top: 10px; padding: 10px 12px; background: var(--accent-tint); border-radius: 8px; font-size: 12px; color: var(--muted); line-height: 1.7; }
.note p { margin: 2px 0; }
.sales-summary { margin-bottom: 14px; background: var(--accent-tint); }
.sales-head { display: flex; align-items: baseline; justify-content: space-between; flex-wrap: wrap; gap: 8px; font-size: 14px; font-weight: 600; }
.sales-head b { font-size: 26px; color: var(--accent); }
.sales-meta { margin-top: 6px; font-size: 12px; color: var(--muted); }
.sales-note { margin-top: 10px; font-size: 13px; line-height: 1.7; color: var(--text); }
.sales-top { margin-top: 10px; display: flex; flex-wrap: wrap; gap: 8px; }
.sales-chip { padding: 4px 10px; background: var(--panel); border: 1px solid var(--line); border-radius: 14px; font-size: 12px; color: var(--muted); }
.tbl-static { width: 100%; border-collapse: collapse; font-size: 12px; white-space: nowrap; }
.tbl-static th { text-align: left; color: var(--muted); font-weight: 500; padding: 7px 8px; border-bottom: 1px solid var(--line); }
.tbl-static td { padding: 7px 8px; border-bottom: 1px solid #f3f4f6; }
.md h4 { font-size: 14px; margin: 12px 0 6px; color: var(--accent); }
.md p { line-height: 1.75; margin: 5px 0; }
.md ul { padding-left: 20px; line-height: 1.8; }
.md .tbl table { border-collapse: collapse; font-size: 12px; }
.md .tbl td { border: 1px solid var(--line); padding: 5px 8px; }
.muted { color: var(--muted); font-size: 12px; font-weight: 400; }
.up { color: #dc2626; }
.down { color: #059669; }
.alerts { display: flex; flex-direction: column; gap: 10px; }
.alert { display: flex; gap: 12px; align-items: flex-start; padding: 11px 13px; border-radius: 9px; border: 1px solid var(--line); background: #fff; }
.alert .badge { flex: 0 0 auto; width: 22px; height: 22px; border-radius: 50%; color: #fff; font-size: 12px; font-weight: 600; display: flex; align-items: center; justify-content: center; }
.alert.high .badge { background: #dc2626; }
.alert.medium .badge { background: #d97706; }
.alert.low .badge { background: #0d9488; }
.alert b { font-size: 13px; }
.alert p { margin: 3px 0 0; font-size: 12px; color: var(--muted); line-height: 1.6; }
.foot { margin-top: 16px; font-size: 11px; text-align: center; }
@media (max-width: 900px) {
  .grid-2 { grid-template-columns: 1fr; }
  .head { flex-direction: column; align-items: flex-start; }
}
</style>
