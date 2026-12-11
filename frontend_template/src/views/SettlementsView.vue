<script setup>
import { computed, onMounted, ref } from 'vue'
import api from '../api'

const rows = ref([])
const loading = ref(true)
const filter = ref('all')
const toast = ref('')

const STATUS = {
  holding: { label: '平台担保中', cls: 's-holding' },
  settled: { label: '已结算给商家', cls: 's-settled' },
  refunded: { label: '已退款', cls: 's-refunded' },
}

async function load() {
  loading.value = true
  try {
    rows.value = await api.get('/shop/admin/settlements')
  } catch (e) {
    toast.value = e.message
    setTimeout(() => toast.value = '', 2400)
  }
  loading.value = false
}
onMounted(load)

const filtered = computed(() => filter.value === 'all' ? rows.value : rows.value.filter(r => r.status === filter.value))
const total = computed(() => rows.value.reduce((s, r) => s + Number(r.amount || 0), 0))
const settledTotal = computed(() => rows.value.filter(r => r.status === 'settled').reduce((s, r) => s + Number(r.amount || 0), 0))
const refundedTotal = computed(() => rows.value.filter(r => r.status === 'refunded').reduce((s, r) => s + Number(r.amount || 0), 0))
</script>

<template>
  <div>
    <div class="summary">
      <div class="box"><span>结算总流水</span><b>¥{{ total.toFixed(2) }}</b></div>
      <div class="box"><span>已结算给商家</span><b class="green">¥{{ settledTotal.toFixed(2) }}</b></div>
      <div class="box"><span>已退款</span><b class="red">¥{{ refundedTotal.toFixed(2) }}</b></div>
    </div>
    <p class="tip">担保交易：买家付款后资金由平台托管，订单签收后才结算给商家；售后退款则原路退回并标记已退款。</p>

    <div class="toolbar">
      <select v-model="filter">
        <option value="all">全部结算</option>
        <option value="settled">已结算</option>
        <option value="refunded">已退款</option>
        <option value="holding">担保中</option>
      </select>
      <button class="refresh" @click="load">刷新</button>
    </div>

    <table class="tbl">
      <thead>
        <tr><th>结算单</th><th>订单</th><th>商品</th><th>金额</th><th>状态</th><th>创建时间</th><th>结算时间</th></tr>
      </thead>
      <tbody>
        <tr v-for="r in filtered" :key="r.id">
          <td>#{{ r.id }}</td>
          <td>{{ r.order_no }}</td>
          <td>{{ r.goods }}</td>
          <td class="amount">¥{{ r.amount.toFixed(2) }}</td>
          <td><span class="status" :class="STATUS[r.status]?.cls">{{ STATUS[r.status]?.label || r.status }}</span></td>
          <td class="muted">{{ r.created_at }}</td>
          <td class="muted">{{ r.settled_at || '—' }}</td>
        </tr>
        <tr v-if="!filtered.length"><td colspan="7" class="empty">{{ loading ? '加载中…' : '暂无结算记录' }}</td></tr>
      </tbody>
    </table>

    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.summary { display: flex; gap: 12px; margin-bottom: 12px; }
.box { flex: 1; background: #fff; border-radius: 10px; padding: 14px 16px; display: flex; flex-direction: column; gap: 6px; }
.box span { font-size: 12px; color: #94a3b8; }
.box b { font-size: 20px; }
.box b.green { color: #16a34a; }
.box b.red { color: #dc2626; }
.tip { font-size: 12px; color: #64748b; background: var(--accent-tint, #f8faff); padding: 9px 12px; border-radius: 8px; margin-bottom: 14px; }
.toolbar { display: flex; align-items: center; gap: 10px; margin-bottom: 14px; }
.toolbar select { padding: 7px 12px; border: 1px solid #e2e8f0; border-radius: 8px; background: #fff; }
.refresh { padding: 7px 16px; border-radius: 8px; background: var(--accent, #2563eb); color: #fff; font-size: 12px; }
.tbl { width: 100%; border-collapse: collapse; background: #fff; border-radius: 10px; overflow: hidden; }
.tbl th { background: var(--accent-soft, #f1f5ff); color: #475569; font-size: 12px; text-align: left; padding: 10px 12px; }
.tbl td { padding: 10px 12px; border-top: 1px solid #f1f5f9; font-size: 13px; }
.amount { color: #dc2626; font-weight: 700; }
.muted { color: #94a3b8; font-size: 12px; }
.status { padding: 2px 10px; border-radius: 10px; font-size: 12px; background: #f1f5f9; color: #64748b; white-space: nowrap; }
.status.s-settled { background: #dcfce7; color: #16a34a; }
.status.s-refunded { background: #fee2e2; color: #dc2626; }
.status.s-holding { background: #fef3c7; color: #b45309; }
.empty { text-align: center; color: #94a3b8; padding: 30px; }
.toast { position: fixed; bottom: 30px; left: 50%; transform: translateX(-50%); background: #1f2937; color: #fff; padding: 10px 20px; border-radius: 20px; font-size: 13px; z-index: 200; }
</style>
