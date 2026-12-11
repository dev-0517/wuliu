<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api'

const router = useRouter()
const orders = ref([])
const loading = ref(true)
const error = ref('')
const STATUS_ICON = { pending: '📥', picked: '📮', transit: '🚚', delivered: '✅', exception: '⚠️', cancelled: '🚫', returning: '↩️', refunded: '💰' }

onMounted(async () => {
  try { orders.value = await api.get('/mobile/my-orders') }
  catch (e) { error.value = e.message }
  loading.value = false
})
</script>

<template>
  <div class="page" style="padding-top:0">
    <div class="hero" @click="router.back()">← 返回</div>

    <div v-if="loading" class="empty">加载中…</div>
    <div v-else-if="error" class="card">{{ error }}</div>
    <template v-else>
      <div class="sec-head"><b>我的快递</b><span class="muted">共 {{ orders.length }} 件</span></div>
      <div v-if="!orders.length" class="empty">暂无快递，去商城下一单试试吧 🛍️</div>
      <div v-for="o in orders" :key="o.id" class="card order-card" @click="router.push(`/order/${o.id}`)">
        <div class="status-icon">{{ STATUS_ICON[o.status] || '📦' }}</div>
        <div class="mid">
          <div class="no">{{ o.order_no }} · {{ o.role }}</div>
          <div class="goods">{{ o.goods }}</div>
          <div class="muted">{{ o.created_at }} · {{ o.weight_kg }}kg</div>
          <a v-if="o.contact_phone" class="tel" :href="`tel:${o.contact_phone}`" @click.stop>📞 {{ o.contact_phone }}</a>
        </div>
        <span class="badge" :class="o.status">{{ o.status_label }}</span>
      </div>
    </template>
  </div>
</template>

<style scoped>
.sec-head { display: flex; justify-content: space-between; align-items: center; margin: 4px 2px 10px; }
.sec-head b { font-size: 15px; }
.tel { display: inline-block; margin-top: 4px; color: #2563eb; font-size: 12px; font-weight: 600; text-decoration: none; }
</style>
