<script setup>
import { computed, onMounted, ref } from 'vue'
import api from '../api'

const products = ref([])
const toast = ref('')
const buying = ref(0)
const myOrders = ref([])

// 待支付订单（取消过支付 / 未付款的商城单）
const unpaidOrders = computed(() => myOrders.value.filter(o => o.payable && !o.paid && o.status === 'pending'))

// 待支付倒计时：10 分钟，超时后端自动取消
const nowTs = ref(Date.now())
setInterval(() => {
  nowTs.value = Date.now()
  if (unpaidOrders.value.some(o => o.expire_at && o.expire_at <= nowTs.value)) refreshPays()
}, 1000)

function remainSec(o) {
  return o.expire_at ? Math.max(0, Math.ceil((o.expire_at - nowTs.value) / 1000)) : null
}
function fmtRemain(s) {
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}

// 支付弹窗状态
const payModal = ref(false)
const payProduct = ref(null)
const payOrder = ref(null)      // { order_id, amount }
const payMethod = ref('wechat')
const payQr = ref('')
const payStep = ref('pick')     // pick=选支付方式 / qr=扫码付款 / done=已提交
const payBusy = ref(false)
const myPays = ref([])

// 地址填写弹窗
const addrModal = ref(false)
const addrProduct = ref(null)
const address = ref(localStorage.getItem('wuliu_address') || '')

// 商品详情弹窗
const detail = ref(null)
function openDetail(p) { detail.value = p }
function buyFromDetail() {
  const p = detail.value
  detail.value = null
  buy(p)
}

async function load() {
  products.value = await api.get('/mobile/products')
  refreshPays()
  handleAliReturn()
}

// 支付宝沙箱支付回跳处理：清掉回跳参数并轮询支付结果
function handleAliReturn() {
  const m = location.hash.match(/ali_return=(\w+)&oid=(\d+)/)
  if (!m) return
  history.replaceState(null, '', location.pathname + '#/mall')
  if (m[1] === 'success') checkAliResult(m[2])
  else toastMsg('未完成支付宝付款，可重新发起支付')
}

async function checkAliResult(oid) {
  toastMsg('正在确认支付宝支付结果…')
  for (let i = 0; i < 6; i++) {
    await new Promise(r => setTimeout(r, 2500))
    try {
      const s = await api.get(`/mobile/alipay/status/${oid}`)
      if (s.paid) {
        toastMsg('✅ 支付宝支付成功，等待管理员审核后发货')
        refreshPays()
        return
      }
    } catch (e) { break }
  }
  toastMsg('暂未查到支付结果，若已付款请稍后在支付记录中查看')
  refreshPays()
}
onMounted(load)

function buy(p) {
  addrProduct.value = p
  addrModal.value = true
}

async function submitBuy() {
  const addr = address.value.trim()
  if (!addr) { toastMsg('请填写收货地址'); return }
  localStorage.setItem('wuliu_address', addr)
  const p = addrProduct.value
  buying.value = p.id
  addrModal.value = false
  try {
    const data = await api.post(`/mobile/buy/${p.id}`, { address: addr })
    payProduct.value = p
    payOrder.value = data
    payStep.value = 'pick'
    payModal.value = true
    refreshPays()
  } catch (e) { toastMsg(e.message) } finally { buying.value = 0 }
}

// 从「待支付订单」重新进入支付页（取消过支付也不丢）
function resumePay(o) {
  payProduct.value = { name: o.goods }
  payOrder.value = { order_id: o.id, amount: o.amount }
  payStep.value = 'pick'
  payModal.value = true
}

// 取消待支付订单
async function cancelOrder(o) {
  try {
    await api.post(`/mobile/cancel/${o.id}`, {})
    toastMsg('订单已取消')
    refreshPays()
  } catch (e) { toastMsg(e.message) }
}

async function chooseMethod(m) {
  payMethod.value = m
  payBusy.value = true
  try {
    // 支付宝：直接跳沙箱收银台真实付款（回调自动记账）；沙箱异常时回落收款码
    if (m === 'alipay') {
      const g = await api.get(`/mobile/alipay/pay/${payOrder.value.order_id}`).catch(() => null)
      if (g && g.url) {
        sessionStorage.setItem('ali_return_oid', String(payOrder.value.order_id))
        toastMsg('正在跳转支付宝沙箱收银台…')
        window.location.href = g.url
        return
      }
      if (g && g.configured === false) toastMsg('沙箱未配置，已切换为扫码支付')
    }
    const data = await api.post(`/mobile/pay/${payOrder.value.order_id}`, { method: m })
    payQr.value = data.qr
    payOrder.value = { ...payOrder.value, amount: data.amount }
    payStep.value = 'qr'
  } catch (e) { toastMsg(e.message) } finally { payBusy.value = false }
}

async function confirmPaid() {
  payBusy.value = true
  try {
    await api.post(`/mobile/pay-confirm/${payOrder.value.order_id}`, { method: payMethod.value })
    payStep.value = 'done'
    refreshPays()
  } catch (e) { toastMsg(e.message) } finally { payBusy.value = false }
}

async function refreshPays() {
  try {
    myPays.value = await api.get('/mobile/my-payments')
    const now = Date.now()
    myOrders.value = (await api.get('/mobile/my-orders'))
      .map(o => o.expire_in != null ? { ...o, expire_at: now + o.expire_in * 1000 } : o)
  } catch { /* ignore */ }
}
refreshPays()

function toastMsg(msg) {
  toast.value = msg
  setTimeout(() => toast.value = '', 2400)
}

function methodLabel(m) { return m === 'wechat' ? '微信支付' : '支付宝' }
function statusLabel(s) { return { paid: '审核中', approved: '已发货', rejected: '已驳回' }[s] || s }
</script>

<template>
  <div class="page">
    <div class="hero">
      <h1>智运商城</h1>
      <p>真实扫码付款 · 后台审核通过后立即派发货物</p>
    </div>

    <div class="grid">
      <div v-for="p in products" :key="p.id" class="card prod" @click="openDetail(p)">
        <img v-if="p.image" class="thumb" :src="p.image" :alt="p.name" loading="lazy" />
        <div v-else class="thumb thumb-emoji" :style="{ background: p.color }">{{ p.emoji }}</div>
        <b class="name">{{ p.name }}</b>
        <div class="muted desc">{{ p.desc }}</div>
        <div class="foot">
          <span class="price">¥{{ p.price }}</span>
          <button class="buy" :disabled="buying === p.id" @click.stop="buy(p)">
            {{ buying === p.id ? '下单中…' : '购买' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 待支付订单（取消过支付可从这里重新进入） -->
    <div v-if="unpaidOrders.length" class="pays">
      <div class="sec-head"><b>待支付订单</b></div>
      <div v-for="o in unpaidOrders" :key="o.id" class="card pay-row">
        <div>
          <b>{{ o.goods }}</b>
          <div class="muted">{{ o.order_no }} · {{ o.created_at }}<template v-if="remainSec(o) !== null"> · <b class="cd">{{ fmtRemain(remainSec(o)) }}</b> 后自动取消</template></div>
        </div>
        <div class="row-btns">
          <button class="ghost sm" @click="cancelOrder(o)">取消</button>
          <button class="buy" @click="resumePay(o)">去支付</button>
        </div>
      </div>
    </div>

    <!-- 我的支付记录 -->
    <div v-if="myPays.length" class="pays">
      <div class="sec-head"><b>支付记录</b></div>
      <div v-for="r in myPays" :key="r.id" class="card pay-row">
        <div>
          <b>{{ r.goods }}</b>
          <div class="muted">{{ r.created_at }} · {{ methodLabel(r.method) }}</div>
        </div>
        <div class="right">
          <span class="price">¥{{ r.amount }}</span>
          <span class="p-status" :class="r.status">{{ statusLabel(r.status) }}</span>
        </div>
      </div>
    </div>

    <!-- 商品详情弹窗 -->
    <div v-if="detail" class="mask" @click.self="detail = null">
      <div class="sheet detail">
        <img v-if="detail.image" class="d-img" :src="detail.image" :alt="detail.name" />
        <div v-else class="d-img d-emoji" :style="{ background: detail.color }">{{ detail.emoji }}</div>
        <div class="d-head">
          <b class="d-name">{{ detail.name }}</b>
          <span class="price d-price">¥{{ detail.price }}</span>
        </div>
        <p class="muted d-desc">{{ detail.desc }}</p>
        <div v-if="detail.detail" class="d-detail">
          <b class="d-sec">商品介绍</b>
          <p v-for="(para, i) in (detail.detail || '').split('\n').filter(x => x.trim())" :key="i" class="d-para">{{ para }}</p>
        </div>
        <div class="d-points">
          <span class="d-tag">正品保障</span><span class="d-tag">发货可查</span><span class="d-tag">微信/支付宝</span>
        </div>
        <button class="m-btn" @click="buyFromDetail">立即购买</button>
        <button class="ghost" @click="detail = null">关闭</button>
      </div>
    </div>

    <!-- 地址填写弹窗 -->
    <div v-if="addrModal" class="mask" @click.self="addrModal = false">
      <div class="sheet">
        <h3>填写收货地址</h3>
        <p class="muted">{{ addrProduct?.name }} · <b class="price">¥{{ addrProduct?.price }}</b></p>
        <textarea v-model="address" class="addr-input" rows="3"
                  placeholder="请输入详细地址，如：xx省xx市xx区xx路xx号"></textarea>
        <button class="m-btn" :disabled="buying !== 0" @click="submitBuy">
          {{ buying !== 0 ? '下单中…' : '确认下单' }}
        </button>
        <button class="ghost" @click="addrModal = false">取消</button>
      </div>
    </div>

    <!-- 支付弹窗 -->
    <div v-if="payModal" class="mask" @click.self="payModal = false">
      <div class="sheet">
        <template v-if="payStep === 'pick'">
          <h3>选择支付方式</h3>
          <p class="muted">{{ payProduct?.name }} · <b class="price">¥{{ payOrder?.amount }}</b></p>
          <button class="m-btn wechat" :disabled="payBusy" @click="chooseMethod('wechat')">💚 微信支付</button>
          <button class="m-btn alipay" :disabled="payBusy" @click="chooseMethod('alipay')">💙 支付宝支付</button>
          <button class="ghost" @click="payModal = false">取消</button>
        </template>

        <template v-else-if="payStep === 'qr'">
          <h3>{{ methodLabel(payMethod) }}扫码付款</h3>
          <img class="qr" :src="payQr" alt="收款码" />
          <p class="muted">请截图或用另一台手机扫描上方收款码<br/>支付金额：<b class="price">¥{{ payOrder?.amount }}</b>，付款后点击下方按钮</p>
          <button class="m-btn" :disabled="payBusy" @click="confirmPaid">我已完成支付</button>
          <button class="ghost" @click="payModal = false">稍后再付</button>
        </template>

        <template v-else>
          <h3>🎉 支付记录已提交</h3>
          <p class="muted">管理员审核通过后货物将立即派发<br/>可在「快递」页查看物流，审核结果见下方支付记录</p>
          <button class="m-btn" @click="payModal = false">知道了</button>
        </template>
      </div>
    </div>

    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; }
.prod { padding: 12px; margin-bottom: 0; }
.thumb {
  aspect-ratio: 1/1; width: 100%; border-radius: 10px;
  object-fit: cover; display: block; margin-bottom: 8px; background: #f3f4f6;
}
.thumb-emoji { display: flex; align-items: center; justify-content: center; font-size: 46px; }
.name { font-size: 14px; display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.desc { margin: 3px 0 8px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.foot { display: flex; justify-content: space-between; align-items: center; }
.price { color: #dc2626; font-weight: 700; font-size: 16px; }
.buy {
  background: #2563eb; color: #fff; border-radius: 14px;
  padding: 5px 16px; font-size: 13px;
}
.buy:disabled { opacity: .55; }
.pays { margin-top: 16px; }
.sec-head { display: flex; justify-content: space-between; margin: 4px 2px 10px; }
.pay-row { display: flex; justify-content: space-between; align-items: center; padding: 12px 14px; }
.pay-row b { font-size: 14px; }
.right { text-align: right; }
.cd { color: #dc2626; }
.row-btns { display: flex; gap: 8px; align-items: center; }
.ghost.sm { width: auto; padding: 0 14px; height: 34px; font-size: 13px; border-radius: 17px; }
.cd { color: #dc2626; }
.p-status { display: block; font-size: 12px; margin-top: 2px; }
.p-status.paid { color: #b45309; }
.p-status.approved { color: #16a34a; }
.p-status.rejected { color: #dc2626; }
.mask { position: fixed; inset: 0; background: rgba(15,23,42,.55); display: flex; align-items: flex-end; z-index: 50; }
.sheet {
  width: 100%; max-width: 480px; margin: 0 auto;
  background: #fff; border-radius: 18px 18px 0 0;
  padding: 20px 18px calc(20px + env(safe-area-inset-bottom));
}
.sheet h3 { margin-bottom: 6px; text-align: center; }
.sheet .muted { text-align: center; margin-bottom: 14px; line-height: 1.6; }
.qr { width: 200px; display: block; margin: 4px auto 10px; border-radius: 10px; border: 1px solid #e5e7eb; }
.m-btn { width: 100%; height: 44px; border-radius: 22px; background: #2563eb; color: #fff; font-size: 15px; margin-bottom: 10px; }
.m-btn.wechat { background: #06c160; }
.m-btn.alipay { background: #1677ff; }
.m-btn:disabled { opacity: .55; }
.ghost { width: 100%; height: 40px; border-radius: 20px; background: #f3f4f6; color: #6b7280; }
.addr-input {
  width: 100%; border: 1px solid #e5e7eb; border-radius: 10px;
  padding: 10px 12px; font-size: 14px; margin-bottom: 14px; resize: none;
}
.addr-input:focus { outline: none; border-color: #2563eb; }

/* 商品详情弹窗 */
.prod { cursor: pointer; }
.detail { text-align: center; }
.d-img {
  width: 100%; aspect-ratio: 1/1; object-fit: cover;
  border-radius: 12px; margin-bottom: 12px; background: #f3f4f6;
}
.d-emoji { display: flex; align-items: center; justify-content: center; font-size: 64px; }
.d-head { display: flex; justify-content: space-between; align-items: center; text-align: left; }
.d-name { font-size: 16px; }
.d-price { font-size: 20px; }
.d-desc { text-align: left; margin: 6px 0 10px; }
.d-detail { text-align: left; margin-bottom: 12px; }
.d-sec { display: block; font-size: 14px; margin-bottom: 6px; }
.d-para { font-size: 13px; color: #4b5563; line-height: 1.8; margin-bottom: 8px; }
.d-points { display: flex; gap: 8px; margin-bottom: 16px; }
.d-tag { background: #f0f5ff; color: #2563eb; font-size: 12px; padding: 4px 10px; border-radius: 6px; }
</style>
