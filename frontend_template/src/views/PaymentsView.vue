<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import api from '../api'

const rows = ref([])
const toast = ref('')
const filter = ref('all')
const loadError = ref('')
const detail = ref(null)
let timer = null

const STATUS = {
  paid: { label: '待审核', cls: 's-paid' },
  approved: { label: '已批准', cls: 's-approved' },
  rejected: { label: '已驳回', cls: 's-rejected' },
}

async function load() {
  try {
    await api.post('/payments/auto-review', {})   // 新到账且核验无误的自动通过
    rows.value = await api.get('/payments')
    loadError.value = ''
  } catch (e) {
    loadError.value = e.message || '加载失败'
  }
}

async function openDetail(r) {
  try {
    detail.value = await api.get(`/payments/${r.id}/detail`)
  } catch (e) {
    toast.value = e.message
    setTimeout(() => toast.value = '', 2400)
  }
}

async function act(r, action) {
  try {
    const data = await api.post(`/payments/${r.id}/${action}`, {})
    toast.value = data.message
    await load()
  } catch (e) {
    toast.value = e.message
  }
  setTimeout(() => toast.value = '', 2400)
}

onMounted(() => {
  load()
  timer = setInterval(load, 5000)   // 每 5 秒自动刷新，付款后无需手动重进
})
onUnmounted(() => { if (timer) clearInterval(timer) })
</script>

<template>
  <div>
    <div v-if="loadError" class="load-error">支付记录加载失败：{{ loadError }}（请确认已登录）</div>
    <div class="filter-row">
      <select v-model="filter">
        <option value="all">全部记录</option>
        <option value="paid">待审核</option>
        <option value="approved">已批准</option>
        <option value="rejected">已驳回</option>
      </select>
    </div>

    <div class="card-grid">
      <div v-for="r in rows.filter(x => filter === 'all' || x.status === filter)" :key="r.id" class="card-item pay-card">
        <div class="pay-head">
          <b>{{ r.order_no }}</b>
          <span class="badge" :class="STATUS[r.status]?.cls">{{ STATUS[r.status]?.label }}</span>
        </div>
        <div>{{ r.goods }}</div>
        <div class="muted">用户：{{ r.username }} · {{ r.created_at }}<span v-if="r.review_source === 'system'" class="auto-tag">系统自动</span></div>
        <div v-if="r.status === 'paid' && r.review_note" class="review-note">{{ r.review_note }}</div>
        <button class="detail-btn" @click="openDetail(r)">查看订单与下单人 ›</button>
        <div class="pay-foot">
          <span class="method">{{ r.method === 'wechat' ? '💚 微信支付' : '💙 支付宝' }}</span>
          <span class="amount">¥{{ r.amount }}</span>
        </div>
        <div v-if="r.status === 'paid'" class="btns">
          <button class="ok" @click="act(r, 'approve')">批准发货</button>
          <button class="no" @click="act(r, 'reject')">驳回</button>
        </div>
        <div v-else-if="r.reviewed_at" class="muted">处理时间：{{ r.reviewed_at }} · {{ r.review_source === 'system' ? '系统自动' : '人工处理' }}</div>
      </div>
    </div>
    <div v-if="!rows.length" class="empty">暂无支付记录，用户在 APP 商城付款后会出现在这里</div>

    <div v-if="detail" class="modal-mask" @click.self="detail = null">
      <div class="modal">
        <div class="pay-head"><b>订单详情 · {{ detail.order.order_no }}</b><button @click="detail = null">关闭</button></div>
        <div class="detail-grid">
          <div><span class="k">下单人</span><span>{{ detail.buyer.display_name }}（{{ detail.buyer.phone }}）</span></div>
          <div><span class="k">商品</span><span>{{ detail.order.goods }} · ¥{{ detail.payment.amount }}</span></div>
          <div><span class="k">收货人</span><span>{{ detail.order.receiver_name }} · {{ detail.order.receiver_phone }}</span></div>
          <div><span class="k">收货地址</span><span>{{ detail.order.receiver_address }}</span></div>
          <div><span class="k">订单状态</span><span>{{ detail.order.status }}</span></div>
          <div><span class="k">支付状态</span><span>{{ STATUS[detail.payment.status]?.label || detail.payment.status }}</span></div>
          <div><span class="k">审核方式</span><span>{{ detail.payment.review_source === 'system' ? '系统自动审核' : '人工审核' }}</span></div>
          <div v-if="detail.payment.review_note"><span class="k">核验说明</span><span>{{ detail.payment.review_note }}</span></div>
          <div><span class="k">承运司机</span><span>{{ detail.driver ? `${detail.driver.name}（${detail.driver.phone}）` : '待派单' }}</span></div>
          <div><span class="k">车辆</span><span>{{ detail.vehicle ? detail.vehicle.plate : '待分配' }}</span></div>
        </div>
      </div>
    </div>

    <div v-if="toast" class="toast-tip">{{ toast }}</div>
  </div>
</template>

<style scoped>
.filter-row { margin-bottom: 14px; }
.filter-row select { padding: 7px 12px; border: 1px solid #d1d5db; border-radius: 8px; }
.pay-card { min-width: 260px; }
.pay-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
.badge { font-size: 12px; padding: 2px 10px; border-radius: 999px; }
.s-paid { background: #fef3c7; color: #b45309; }
.s-approved { background: #dcfce7; color: #15803d; }
.s-rejected { background: #fee2e2; color: #b91c1c; }
.pay-foot { display: flex; justify-content: space-between; margin: 8px 0; font-weight: 600; }
.amount { color: #dc2626; font-size: 17px; }
.btns { display: flex; gap: 8px; }
.btns button { flex: 1; padding: 7px 0; border-radius: 8px; font-size: 13px; }
.btns .ok { background: #16a34a; color: #fff; }
.btns .no { background: #f3f4f6; color: #6b7280; }
.toast-tip { position: fixed; bottom: 30px; left: 50%; transform: translateX(-50%); background: #111827; color: #fff; padding: 10px 20px; border-radius: 10px; }
.empty { color: #9ca3af; text-align: center; padding: 40px 0; }
.load-error { background: #fee2e2; color: #b91c1c; padding: 10px 14px; border-radius: 8px; margin-bottom: 12px; font-size: 13px; }
.detail-btn { width: 100%; margin-top: 8px; padding: 6px 0; border-radius: 8px; background: #eff6ff; color: #2563eb; font-size: 13px; }
.auto-tag { margin-left: 8px; font-size: 11px; color: #64748b; background: #f1f5f9; padding: 1px 6px; border-radius: 999px; }
.review-note { font-size: 12px; color: #92400e; background: #fffbeb; padding: 5px 8px; border-radius: 6px; margin-top: 8px; }
.modal-mask { position: fixed; inset: 0; background: rgba(15,23,42,.5); display: flex; align-items: center; justify-content: center; z-index: 100; }
.modal { width: min(560px, 92vw); background: #fff; border-radius: 14px; padding: 20px; }
.modal .pay-head { margin-bottom: 14px; }
.modal button { border: 1px solid #d1d5db; border-radius: 6px; padding: 5px 12px; }
.detail-grid > div { display: flex; justify-content: space-between; gap: 12px; padding: 8px 0; border-bottom: 1px solid #f3f4f6; font-size: 14px; }
.detail-grid .k { color: #6b7280; white-space: nowrap; }
</style>
