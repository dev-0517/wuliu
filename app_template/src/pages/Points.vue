<script setup>
import { onMounted, ref } from 'vue'
import api from '../api'

const balance = ref(0)
const logs = ref([])
const coupons = ref([])
const cost = ref(100)
const toast = ref('')
const buyPoints = ref(500)
const buyBusy = ref(false)

async function load() {
  try {
    const d = await api.get('/points')
    balance.value = d.balance ?? 0
    logs.value = d.items || []
  } catch { /* 静默 */ }
  try { coupons.value = await api.get('/points/coupons') } catch { /* 静默 */ }
}
function msg(s) { toast.value = s; setTimeout(() => { toast.value = '' }, 2500) }

async function redeem() {
  if (cost.value < 100) return msg('最低 100 分起兑')
  if (balance.value < cost.value) return msg('积分不足')
  try {
    const d = await api.post('/points/redeem', { cost: Number(cost.value) })
    balance.value = d.balance
    msg(`兑换成功，获得 ¥${d.coupon?.amount ?? (Number(cost.value) / 100)} 优惠券`)
    load()
  } catch (e) { msg(e.message) }
}

async function buy() {
  if (buyPoints.value < 100) return msg('最低购买 100 分')
  buyBusy.value = true
  try {
    const d = await api.post('/points/buy', { points: Number(buyPoints.value) })
    sessionStorage.setItem('pts_order', d.order_no)
    window.location.href = d.url   // 跳转支付宝沙箱收银台：可用虚拟账号密码付款
  } catch (e) { msg(e.message); buyBusy.value = false }
}

// 收银台支付完成回跳：确认到账后刷新余额
async function handleAliReturn() {
  const m = location.hash.match(/ali_return=(\w+)&no=([A-Za-z0-9]+)/)
  if (!m) return
  history.replaceState(null, '', location.pathname + '#/points')
  if (m[1] !== 'success') return msg('未完成支付宝付款，可重新发起')
  msg('正在确认支付宝支付结果…')
  for (let i = 0; i < 8; i++) {
    await new Promise(r => setTimeout(r, 2000))
    try {
      const s = await api.get(`/points/buy/status/${m[2]}`)
      if (s.paid) {
        msg(`支付成功，${s.points} 积分已到账`)
        load()
        return
      }
    } catch { break }
  }
  msg('暂未查到到账结果，若已付款请稍后查看积分明细')
  load()
}

onMounted(() => { load(); handleAliReturn() })
</script>

<template>
  <div class="page">
    <header class="hero points-hero">
      <h1>🎁 我的积分</h1>
      <p>下单、签收、评价都能赚积分</p>
      <div class="big">{{ balance }}<small> 分</small></div>
    </header>

    <div class="card redeem">
      <h3>积分兑换优惠券</h3>
      <p class="muted">100 积分 = ¥1 券，下单结算时可直接抵扣</p>
      <div class="redeem-row">
        <input type="number" v-model.number="cost" min="100" step="50" />
        <button @click="redeem">兑换</button>
      </div>
    </div>

    <div class="card buy">
      <h3>💙 支付宝沙箱购买积分</h3>
      <p class="muted">100 分 = ¥1，跳转收银台可用虚拟账号密码付款</p>
      <div class="redeem-row">
        <input type="number" v-model.number="buyPoints" min="100" step="100" />
        <button class="ali" :disabled="buyBusy" @click="buy">{{ buyBusy ? '生成中…' : '支付宝购买' }}</button>
      </div>
    </div>

    <div class="sec-head"><b>我的优惠券</b></div>
    <div v-if="!coupons.length" class="empty">还没有优惠券，兑换后下单可抵扣</div>
    <div v-for="c in coupons" :key="c.id" class="log coupon">
      <div>
        <b>¥{{ c.amount }} 抵扣券</b>
        <span>{{ c.code }} · {{ c.time }}</span>
      </div>
      <strong :class="c.status === 'unused' ? 'plus' : 'used'">{{ c.status === 'unused' ? '待使用' : '已使用' }}</strong>
    </div>

    <div class="sec-head"><b>积分明细</b></div>
    <div v-if="!logs.length" class="empty">还没有积分记录，完成一单就能获得积分</div>
    <div v-for="l in logs" :key="l.id" class="log">
      <div><b>{{ l.reason }}</b><span>{{ l.time }}</span></div>
      <strong :class="l.change >= 0 ? 'plus' : 'minus'">{{ l.change >= 0 ? '+' : '' }}{{ l.change }}</strong>
    </div>
    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.hero.points-hero { text-align: center; padding: 18px; }
.hero .big { font-size: 38px; font-weight: 800; margin-top: 8px; }
.hero .big small { font-size: 14px; font-weight: 400; }
.redeem { margin: 12px; }
.redeem h3 { margin: 0 0 6px; font-size: 15px; }
.redeem .muted { font-size: 12px; color: #9ca3af; margin: 0 0 10px; }
.redeem-row { display: flex; gap: 8px; }
.redeem-row input { flex: 1; border: 1px solid #e5e7eb; border-radius: 8px; padding: 8px 10px; font-size: 14px; }
.redeem-row button { border: none; background: #4f46e5; color: #fff; border-radius: 8px; padding: 8px 16px; font-size: 14px; }
.redeem-row button.ali { background: #1677ff; }
.buy h3 { margin: 0 0 6px; font-size: 15px; }
.buy .muted { font-size: 12px; color: #9ca3af; margin: 0 0 10px; }
.sec-head { margin: 16px 12px 8px; font-size: 14px; }
.empty { text-align: center; color: #9ca3af; font-size: 12px; padding: 24px; }
.log { display: flex; justify-content: space-between; align-items: center; margin: 0 12px 6px; padding: 10px 12px; background: #fff; border-radius: 10px; }
.log div b { display: block; font-size: 13px; }
.log div span { font-size: 11px; color: #9ca3af; }
.log strong { font-size: 16px; }
.log .plus { color: #e11d48; }
.log .minus { color: #16a34a; }
.log .used { color: #9ca3af; font-size: 13px; }
.log.coupon strong { font-size: 13px; }
.toast { position: fixed; left: 50%; bottom: 90px; transform: translateX(-50%); background: rgba(0,0,0,.8); color: #fff; padding: 8px 16px; border-radius: 18px; font-size: 13px; z-index: 99; }
</style>
