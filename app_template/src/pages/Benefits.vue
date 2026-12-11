<script setup>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '../api'

const route = useRoute()
const router = useRouter()
const templates = ref([])
const coupons = ref([])
const toast = ref('')
const busy = ref(0)

function msg(t) { toast.value = t; setTimeout(() => toast.value = '', 2400) }

async function load() {
  try {
    const [tpl, mine] = await Promise.all([
      api.get('/benefits/templates'), api.get('/points/coupons'),
    ])
    templates.value = tpl
    coupons.value = mine
  } catch (e) { msg(e.message) }
  const q = route.query
  if (q.ali_return === 'success' && q.no) {
    // 现金抢购回跳：轮询到账
    for (let i = 0; i < 12; i++) {
      await new Promise(r => setTimeout(r, 2000))
      try {
        const s = await api.get(`/benefits/buy/status/${q.no}`)
        if (s.paid) { msg('抢购成功，券已到账'); await load(); break }
      } catch { break }
    }
  }
}

async function claim(t) {
  busy.value = t.id
  try {
    const d = await api.post(`/benefits/claim/${t.id}`, {})
    msg(`领取成功，¥${d.coupon.amount} 券已到账`)
    await load()
  } catch (e) { msg(e.message) } finally { busy.value = 0 }
}

async function buy(t) {
  busy.value = t.id
  try {
    const d = await api.post(`/benefits/buy/${t.id}`, {})
    location.href = d.url
  } catch (e) { msg(e.message) } finally { busy.value = 0 }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="hero">
      <h1>🎟️ 超值福利</h1>
      <p>领券寄件更省 · 我的券 {{ coupons.filter(c => c.status === 'unused').length }} 张</p>
    </div>

    <div class="card" style="margin-top:-30px">
      <div class="sec-title">可领优惠券</div>
      <div v-for="t in templates" :key="t.id" class="tpl">
        <div class="tpl-amount"><small>¥</small>{{ t.amount }}</div>
        <div class="tpl-info">
          <b>{{ t.title }}</b>
          <div class="muted">{{ t.desc }}</div>
          <div class="muted">
            <template v-if="t.kind === 'free'">免费领 · 限 {{ t.per_user }} 张</template>
            <template v-else-if="t.kind === 'points'">{{ t.cost_points }} 积分兑换</template>
            <template v-else>¥{{ t.price }} 限时限量抢购</template>
          </div>
        </div>
        <button class="get" :disabled="busy === t.id || !t.available"
                @click="t.kind === 'cash' ? buy(t) : claim(t)">
          {{ busy === t.id ? '…' : (t.kind === 'cash' ? '去抢购' : (t.available ? '领取' : '已领')) }}
        </button>
      </div>
    </div>

    <div class="sec-head"><b>我的优惠券</b><span class="muted">下单可直接抵扣</span></div>
    <div v-if="!coupons.length" class="empty">暂无优惠券，先领一张吧</div>
    <div v-for="c in coupons" :key="c.id" class="card coupon" :class="{ used: c.status === 'used' }">
      <div class="amount"><small>¥</small>{{ c.amount }}</div>
      <div class="info">
        <b>{{ c.source === 'redeem' ? '积分兑换券' : (c.source === 'bonus' ? '充值赠送券' : '领取优惠券') }}</b>
        <div class="muted">{{ c.code }} · {{ c.time }}</div>
      </div>
      <span class="state">{{ c.status === 'used' ? '已使用' : '待使用' }}</span>
    </div>

    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.sec-title { font-size: 15px; font-weight: 600; margin-bottom: 12px; }
.sec-head { display: flex; justify-content: space-between; align-items: center; margin: 16px 2px 10px; }
.tpl, .coupon { display: flex; align-items: center; gap: 12px; }
.tpl { padding: 12px 0; border-bottom: 1px solid #f1f3f7; }
.tpl:last-child { border-bottom: none; }
.tpl-amount, .amount { color: #e11d48; font-size: 26px; font-weight: 700; min-width: 62px; text-align: center; }
.tpl-amount small, .amount small { font-size: 13px; }
.tpl-info, .info { flex: 1; min-width: 0; }
.tpl-info b, .info b { font-size: 14px; }
.get { background: #e11d48; color: #fff; border-radius: 16px; padding: 6px 14px; font-size: 13px; }
.get:disabled { background: #e5e7eb; color: #9ca3af; }
.coupon { margin-bottom: 8px; }
.coupon.used { opacity: .55; }
.coupon.used .amount { color: #9ca3af; }
.state { font-size: 12px; color: #e11d48; }
.coupon.used .state { color: #9ca3af; }
</style>
