<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import api from '../api'

const route = useRoute()
const info = ref(null)
const toast = ref('')
const busy = ref(false)
function msg(t) { toast.value = t; setTimeout(() => toast.value = '', 2400) }

async function load() {
  try { info.value = await api.get('/benefits/member') } catch (e) { msg(e.message) }
  const q = route.query
  if (q.ali_return === 'success' && q.no) {
    for (let i = 0; i < 12; i++) {
      await new Promise(r => setTimeout(r, 2000))
      try {
        const s = await api.get(`/benefits/recharge/status/${q.no}`)
        if (s.paid) { msg(`充值成功，¥${s.balance} 余额已到账`); await load(); break }
      } catch { break }
    }
  }
}

async function recharge(p) {
  busy.value = true
  try {
    const d = await api.post('/benefits/recharge', { amount: p.amount })
    location.href = d.url
  } catch (e) { msg(e.message) } finally { busy.value = false }
}
onMounted(load)
</script>

<template>
  <div class="page">
    <div class="hero member">
      <div class="avatar">{{ info?.level?.icon || '👤' }}</div>
      <h1>{{ info?.level?.name || '会员中心' }}</h1>
      <p>{{ info?.display_name || '' }} · 再得 {{ Math.max(0, (info?.level?.next_threshold || 0) - info?.level?.points || 0) }} 分升级</p>
      <div class="progress"><i :style="{ width: (info?.level?.progress || 0) + '%' }"></i></div>
    </div>

    <div class="card assets" style="margin-top:-24px">
      <div><b>¥{{ info?.balance ?? '0.00' }}</b><span>账户余额</span></div>
      <div><b>{{ info?.points ?? 0 }}</b><span>积分</span></div>
      <div><b>{{ info?.coupon_count ?? 0 }}</b><span>可用券</span></div>
    </div>

    <div class="card">
      <div class="sec-title">🎁 充值返利 · 多充多返</div>
      <div v-for="p in info?.plans || []" :key="p.amount" class="plan">
        <div><b>充 ¥{{ p.amount }}</b><div class="muted">{{ p.title }}</div></div>
        <button :disabled="busy" @click="recharge(p)">充值</button>
      </div>
      <p class="tip">充值满 100 元再送 ¥5 寄件券 · 支付宝沙箱支付，虚拟账号可直接付款</p>
    </div>

    <div class="card">
      <div class="sec-title">会员权益</div>
      <p class="perks">{{ info?.level?.perks || '基础寄件与商城权益' }}</p>
      <div class="muted">等级按积分自动升级：普通 0 · 大众 200 · 黄金 1000 · 铂金 5000</div>
    </div>

    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.member { text-align: center; padding-bottom: 48px; }
.member .avatar { font-size: 40px; }
.member h1 { margin-top: 4px; }
.progress { height: 5px; background: rgba(255,255,255,.3); border-radius: 3px; margin-top: 12px; }
.progress i { display: block; height: 100%; background: #fbbf24; border-radius: 3px; }
.assets { display: flex; text-align: center; }
.assets div { flex: 1; }
.assets div + div { border-left: 1px solid #f1f3f7; }
.assets b { display: block; font-size: 19px; color: #1f2937; }
.assets span { font-size: 12px; color: #9ca3af; }
.sec-title { font-size: 15px; font-weight: 600; margin-bottom: 12px; }
.plan { display: flex; justify-content: space-between; align-items: center; padding: 10px 0; border-bottom: 1px solid #f1f3f7; }
.plan:last-of-type { border-bottom: none; }
.plan button { background: #e11d48; color: #fff; border-radius: 16px; padding: 6px 18px; }
.tip { font-size: 12px; color: #9ca3af; margin-top: 10px; line-height: 1.6; }
.perks { margin-bottom: 6px; color: #b45309; }
</style>
