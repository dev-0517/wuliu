<script setup>
import { onMounted, ref } from 'vue'
import api from '../api'

const balance = ref(0)
const logs = ref([])
const cost = ref(100)
const toast = ref('')
const buyPoints = ref(500)
const buyModal = ref(false)
const buyQr = ref('')
const buyOrder = ref('')
const buyAmount = ref(0)
const buyBusy = ref(false)

async function load() {
  try {
    const d = await api.get('/points')
    balance.value = d.balance ?? 0
    logs.value = d.items || []
  } catch { /* 静默 */ }
}
function msg(s) { toast.value = s; setTimeout(() => { toast.value = '' }, 2500) }

async function redeem() {
  if (cost.value < 100) return msg('最低 100 分起兑')
  if (balance.value < cost.value) return msg('积分不足')
  try {
    const d = await api.post('/points/redeem', { cost: Number(cost.value) })
    balance.value = d.balance
    msg(`兑换成功，已使用 ${cost.value} 积分`)
    load()
  } catch (e) { msg(e.message) }
}

async function buy() {
  if (buyPoints.value < 100) return msg('最低购买 100 分')
  buyBusy.value = true
  try {
    const d = await api.post('/points/buy', { points: Number(buyPoints.value) })
    buyQr.value = d.qr
    buyOrder.value = d.order_no
    buyAmount.value = d.amount
    buyModal.value = true
    waitPaid(d.order_no)
  } catch (e) { msg(e.message) } finally { buyBusy.value = false }
}

async function waitPaid(orderNo) {
  for (let i = 0; i < 24; i++) {
    await new Promise(r => setTimeout(r, 2500))
    try {
      const s = await api.get(`/points/buy/status/${orderNo}`)
      if (s.paid) {
        buyModal.value = false
        msg(`支付成功，${s.points} 积分已到账`)
        load()
        return
      }
    } catch (e) { break }
  }
  msg('暂未查到到账结果，付款后请稍后查看积分明细')
}

onMounted(load)
</script>

<template>
  <div class="page">
    <header class="hero points-hero">
      <h1>🎁 我的积分</h1>
      <p>下单、签收、评价都能赚积分</p>
      <div class="big">{{ balance }}<small> 分</small></div>
    </header>

    <div class="card redeem">
      <h3>积分兑换优惠券权益</h3>
      <p class="muted">100 积分起兑，兑换后客服会在下单时为你说明用法</p>
      <div class="redeem-row">
        <input type="number" v-model.number="cost" min="100" step="50" />
        <button @click="redeem">兑换</button>
      </div>
    </div>

    <div class="card buy">
      <h3>💙 支付宝沙箱购买积分</h3>
      <p class="muted">100 分 = ¥1，支付成功后自动到账</p>
      <div class="redeem-row">
        <input type="number" v-model.number="buyPoints" min="100" step="100" />
        <button class="ali" :disabled="buyBusy" @click="buy">{{ buyBusy ? '生成中…' : '支付宝购买' }}</button>
      </div>
    </div>

    <div class="sec-head"><b>积分明细</b></div>
    <div v-if="!logs.length" class="empty">还没有积分记录，完成一单就能获得积分</div>
    <div v-for="l in logs" :key="l.id" class="log">
      <div><b>{{ l.reason }}</b><span>{{ l.time }}</span></div>
      <strong :class="l.change >= 0 ? 'plus' : 'minus'">{{ l.change >= 0 ? '+' : '' }}{{ l.change }}</strong>
    </div>
    <!-- 积分购买二维码 -->
    <div v-if="buyModal" class="mask" @click.self="buyModal = false">
      <div class="sheet">
        <h3>支付宝扫码付款</h3>
        <img class="qr" :src="buyQr" alt="支付宝收款码" />
        <p class="muted">用支付宝沙箱扫码支付 <b class="price">¥{{ buyAmount }}</b><br/>到账后自动关闭，请勿重复付款</p>
        <p class="muted order-no">订单号 {{ buyOrder }}</p>
        <button class="ghost" @click="buyModal = false">稍后再付</button>
      </div>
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
.mask { position: fixed; inset: 0; background: rgba(15,23,42,.55); display: flex; align-items: flex-end; z-index: 50; }
.sheet { width: 100%; max-width: 480px; margin: 0 auto; background: #fff; border-radius: 18px 18px 0 0; padding: 20px 18px calc(20px + env(safe-area-inset-bottom)); text-align: center; }
.sheet h3 { margin-bottom: 12px; }
.qr { width: 200px; height: 200px; border-radius: 12px; border: 1px solid #eef0f4; }
.price { color: #e11d48; font-size: 16px; }
.order-no { font-size: 11px; word-break: break-all; }
.ghost { width: 100%; height: 40px; border-radius: 20px; background: #f3f4f6; color: #6b7280; margin-top: 10px; }
.sec-head { margin: 16px 12px 8px; font-size: 14px; }
.empty { text-align: center; color: #9ca3af; font-size: 12px; padding: 24px; }
.log { display: flex; justify-content: space-between; align-items: center; margin: 0 12px 6px; padding: 10px 12px; background: #fff; border-radius: 10px; }
.log div b { display: block; font-size: 13px; }
.log div span { font-size: 11px; color: #9ca3af; }
.log strong { font-size: 16px; }
.log .plus { color: #e11d48; }
.log .minus { color: #16a34a; }
.toast { position: fixed; left: 50%; bottom: 90px; transform: translateX(-50%); background: rgba(0,0,0,.8); color: #fff; padding: 8px 16px; border-radius: 18px; font-size: 13px; z-index: 99; }
</style>
