<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '../api'

const route = useRoute()
const router = useRouter()
const order = ref(null)
const tracks = ref([])
const driverReviews = ref([])
const error = ref('')
const driverRating = ref(5)
const driverContent = ref('')

const STEPS = [
  { key: 'pending', label: '已下单' },
  { key: 'picked', label: '已揽收' },
  { key: 'transit', label: '运输中' },
  { key: 'delivered', label: '已签收' },
]
const stepIdx = computed(() => {
  const s = order.value?.status
  if (s === 'exception') return 1
  return Math.max(0, STEPS.findIndex(x => x.key === s))
})

onMounted(async () => {
  try {
    order.value = await api.get(`/mobile/my-orders/${route.params.id}`)
    tracks.value = await api.get(`/mobile/my-orders/${route.params.id}/tracks`)
    if (order.value.driver_id) {
      driverReviews.value = await api.get(`/reviews?target_type=driver&target_id=${order.value.driver_id}&order_id=${order.value.id}`)
    }
  } catch (e) { error.value = e.message }
})

const canReviewDriver = computed(() =>
  order.value?.driver_id && ['transit', 'delivered'].includes(order.value.status) && !driverReviews.value.length)

async function deleteOrder() {
  if (!confirm('确认删除该订单？删除后不可恢复')) return
  try {
    await api.delete(`/mobile/my-orders/${route.params.id}`)
    router.back()
  } catch (e) { cancelMsg.value = e.message }
}

async function submitDriverReview() {
  if (!driverContent.value.trim()) { cancelMsg.value = '请填写评价内容'; return }
  try {
    await api.post('/reviews', {
      order_id: order.value.id, target_type: 'driver', target_id: order.value.driver_id,
      rating: driverRating.value, content: driverContent.value.trim(),
    })
    driverContent.value = ''
    driverReviews.value = await api.get(`/reviews?target_type=driver&target_id=${order.value.driver_id}&order_id=${order.value.id}`)
    cancelMsg.value = '评价已提交'
  } catch (e) { cancelMsg.value = e.message }
}

// 用户取消订单（待揽收状态可直接取消）
const cancelMsg = ref('')
async function cancelOrder() {
  try {
    const data = await api.post(`/mobile/cancel/${route.params.id}`, {})
    cancelMsg.value = data.message
    order.value = await api.get(`/mobile/my-orders/${route.params.id}`)
    tracks.value = await api.get(`/mobile/my-orders/${route.params.id}/tracks`)
  } catch (e) { cancelMsg.value = e.message }
}
</script>

<template>
  <div class="page" style="padding-top:0">
    <div class="hero" @click="$router.back()">← 返回</div>

    <div v-if="error" class="card">{{ error }}</div>
    <template v-else-if="order">
      <!-- 物流进度条 -->
      <div class="card">
        <div class="big-status">
          {{ { pending: '待揽收', picked: '已揽收', transit: '运输中', delivered: '已签收', exception: '异常', cancelled: '已取消', returning: '退货中', refunded: '已退款' }[order.status] }}
        </div>
        <div class="steps">
          <div v-for="(s, i) in STEPS" :key="s.key" class="step" :class="{ done: i <= stepIdx, cur: i === stepIdx }">
            <span class="dot"></span><span class="lb">{{ s.label }}</span>
          </div>
        </div>
        <div class="meta">
          <div>运单号：{{ order.order_no }}</div>
          <div v-if="order.carrier">承运商：<b>{{ order.carrier }}</b> · {{ { normal: '普通', urgent: '加急', critical: '特急' }[order.urgency] || '普通' }}{{ order.pickup_type === 'door' ? ' · 上门取件' : '' }}</div>
          <div v-if="order.dispatch_note" class="muted dispatch-note">派单：{{ order.dispatch_note }}</div>
          <div>货物：{{ order.goods }}（{{ order.weight_kg }}kg）</div>
          <div>寄件：{{ order.sender_address }}</div>
          <div>收件：{{ order.receiver_address }}</div>
          <div v-if="order.receiver_name">收货人：{{ order.receiver_name }} {{ order.receiver_phone }}</div>
          <div v-if="order.contact_phone" class="phone-line">
            联系电话：<a :href="`tel:${order.contact_phone}`" class="tel">{{ order.contact_phone }} 📞 点击拨打</a>
          </div>
        </div>
        <div v-if="order.pickup_code && ['picked', 'transit', 'delivered'].includes(order.status)" class="pickup">
          🔑 取件码：<b>{{ order.pickup_code }}</b> <span class="muted">（凭码在驿站/快递柜取件）</span>
        </div>
        <div v-if="order.settlement_status" class="muted settle">
          资金结算：{{ { unsettled: '平台担保中（签收后结算）', settled: '已结算给商家', refunded: '已退款' }[order.settlement_status] || order.settlement_status }}
        </div>
        <button v-if="['picked', 'transit'].includes(order.status)" class="map-btn" @click="router.push(`/order/${order.id}/map`)">🗺️ 查看实时路况</button>
        <button v-if="['picked', 'transit', 'delivered'].includes(order.status)" class="as-btn" @click="router.push(`/after-sale`)">申请售后 / 退款</button>
        <button v-if="order.status === 'pending'" class="cancel-btn" @click="cancelOrder">取消订单</button>
        <button v-if="order.status === 'pending' || order.status === 'cancelled'" class="delete-btn" @click="deleteOrder">删除订单</button>
        <div v-if="cancelMsg" class="muted" style="margin-top:8px">{{ cancelMsg }}</div>
      </div>

      <!-- 司机评价 -->
      <div v-if="order.driver_id || driverReviews.length" class="card">
        <b>司机评价</b>
        <div v-for="r in driverReviews" :key="r.id" class="tl-item" style="padding-top:8px">
          <div class="tl-note">{{ r.reviewer }} · {{ '★'.repeat(r.rating) }}{{ '☆'.repeat(5 - r.rating) }} <span v-if="r.positive" style="color:#16a34a">好评</span></div>
          <div class="muted">{{ r.content }} · {{ r.created_at }}</div>
        </div>
        <div v-if="canReviewDriver" class="d-review-form">
          <select v-model.number="driverRating"><option v-for="n in 5" :key="n" :value="n">{{ n }} 分</option></select>
          <textarea v-model="driverContent" rows="2" placeholder="评价运输员服务…"></textarea>
          <button class="m-btn" @click="submitDriverReview">提交评价</button>
        </div>
      </div>

      <!-- 轨迹时间线 -->
      <div class="card">
        <b>物流轨迹</b>
        <div class="tl">
          <div v-for="t in [...tracks].reverse()" :key="t.id" class="tl-item">
            <span class="tl-dot"></span>
            <div>
              <div class="tl-note">{{ t.note || t.location }}</div>
              <div class="muted">{{ t.created_at?.replace('T', ' ')?.slice(0, 16) }} · {{ t.location }}</div>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.hero { cursor: pointer; }
.big-status { font-size: 20px; font-weight: 700; margin-bottom: 12px; }
.steps { display: flex; justify-content: space-between; margin-bottom: 12px; }
.step { text-align: center; flex: 1; position: relative; }
.step .dot {
  display: block; width: 12px; height: 12px; border-radius: 50%;
  background: #e5e7eb; margin: 0 auto 4px;
}
.step.done .dot { background: #2563eb; }
.step.cur .dot { box-shadow: 0 0 0 4px rgba(37,99,235,.2); }
.step .lb { font-size: 11px; color: #9ca3af; }
.step.done .lb { color: #2563eb; }
.meta { font-size: 13px; color: #4b5563; line-height: 1.9; }
.phone-line { margin-top: 4px; }
.tel { color: #2563eb; font-weight: 700; text-decoration: none; }
.tl { margin-top: 10px; }
.tl-item { position: relative; padding: 0 0 16px 18px; border-left: 2px solid #e5e7eb; }
.tl-item:last-child { border-left-color: transparent; padding-bottom: 0; }
.tl-dot {
  position: absolute; left: -6px; top: 3px;
  width: 10px; height: 10px; border-radius: 50%; background: #2563eb;
}
.tl-note { font-size: 13px; margin-bottom: 2px; }
.pickup { margin-top: 10px; padding: 9px 12px; background: #fffbeb; border-radius: 8px; font-size: 14px; color: #b45309; }
.pickup b { font-size: 18px; letter-spacing: 2px; }
.settle { margin-top: 6px; font-size: 12px; }
.dispatch-note { font-size: 12px; margin-top: 2px; }
.as-btn { display: block; width: 100%; margin-top: 8px; height: 40px; border-radius: 20px; background: #fff1f2; color: #e11d48; font-size: 14px; }
.map-btn {
  width: 100%; height: 42px; margin-top: 12px; border-radius: 21px;
  background: #2563eb; color: #fff; font-size: 14px; font-weight: 600;
}
.cancel-btn {
  width: 100%; height: 40px; margin-top: 8px; border-radius: 20px;
  background: #fef2f2; color: #dc2626; font-size: 14px;
}
.delete-btn {
  width: 100%; height: 40px; margin-top: 8px; border-radius: 20px;
  background: #f3f4f6; color: #6b7280; font-size: 14px;
}
.d-review-form { margin-top: 10px; }
.d-review-form select, .d-review-form textarea { width: 100%; margin-bottom: 8px; border: 1px solid #e5e7eb; border-radius: 6px; padding: 6px 8px; font-size: 13px; }
.d-review-form select { width: 80px; }
</style>
