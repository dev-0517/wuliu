<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api'
import { geocode } from '../amap'

const router = useRouter()
const items = ref([])
const total = ref(0)
const toast = ref('')
const checking = ref(false)
const address = ref({ name: '', phone: '', address: '' })
const showCheckout = ref(false)
const couponList = ref([])
const selectedCoupon = ref('')
const geoPos = ref(null)

const selectedItems = computed(() => items.value.filter(i => i.selected))

function msg(m) { toast.value = m; setTimeout(() => toast.value = '', 2400) }

async function load() {
  try {
    const d = await api.get('/shop/cart')
    items.value = d.items
    total.value = d.total
  } catch (e) { msg(e.message) }
}
onMounted(load)

async function changeQty(item, delta) {
  const q = Math.max(1, Math.min(item.stock || 99, item.quantity + delta))
  if (q === item.quantity) return
  try {
    await api.put(`/shop/cart/${item.id}`, { quantity: q })
    await load()
  } catch (e) { msg(e.message) }
}
async function toggle(item) {
  try {
    await api.put(`/shop/cart/${item.id}`, { selected: item.selected ? 0 : 1 })
    await load()
  } catch (e) { msg(e.message) }
}
async function remove(item) {
  try {
    await api.delete(`/shop/cart/${item.id}`)
    msg('已移除'); await load()
  } catch (e) { msg(e.message) }
}

async function openCheckout() {
  if (!selectedItems.value.length) { msg('请先勾选商品'); return }
  // 预填默认地址
  try {
    const list = await api.get('/shop/addresses')
    const def = list.find(a => a.is_default) || list[0]
    if (def) {
      address.value = { name: def.receiver_name, phone: def.phone, address: def.address }
      geoPos.value = (def.lng != null && def.lat != null) ? { lng: def.lng, lat: def.lat } : null
    }
  } catch { /* ignore */ }
  try { couponList.value = (await api.get('/points/coupons')).filter(c => c.status === 'unused') }
  catch { couponList.value = [] }
  selectedCoupon.value = ''
  showCheckout.value = true
}

const couponAmount = computed(() => {
  const c = couponList.value.find(x => String(x.id) === String(selectedCoupon.value))
  return c ? Number(c.amount) : 0
})
const payable = computed(() => Math.max(0.01, total.value - couponAmount.value).toFixed(2))

async function submit() {
  const a = address.value
  if (!a.name.trim()) { msg('请填写收货人'); return }
  if (!/^1[3-9]\d{9}$/.test(a.phone.trim())) { msg('请填写正确的手机号'); return }
  if (!a.address.trim()) { msg('请填写收货地址'); return }
  checking.value = true
  try {
    let dest = geoPos.value
    try { dest = (await geocode(a.address)) || dest } catch { /* ignore */ }
    const d = await api.post('/shop/cart/checkout', {
      receiver_name: a.name.trim(), receiver_phone: a.phone.trim(), address: a.address.trim(),
      dest_lng: dest?.lng, dest_lat: dest?.lat,
      coupon_id: selectedCoupon.value || null,
    })
    showCheckout.value = false
    msg(`已生成 ${d.orders.length} 笔订单`)
    await load()
    router.push('/mall')
  } catch (e) { msg(e.message) } finally { checking.value = false }
}
</script>

<template>
  <div class="page">
    <div class="hero">
      <h1>购物车 <span class="count">{{ items.length }}</span></h1>
      <p>选中商品批量结算，支持数量与规格</p>
    </div>

    <div v-if="!items.length" class="empty">购物车是空的，去商城逛逛吧 🛍️</div>
    <template v-else>
      <div v-for="i in items" :key="i.id" class="card cart-row">
        <label class="chk"><input type="checkbox" :checked="i.selected" @change="toggle(i)" /></label>
        <img v-if="i.image" class="thumb" :src="i.image" :alt="i.name" />
        <div v-else class="thumb emoji" :style="{ background: i.color || '#e0f2fe' }">{{ i.emoji || '📦' }}</div>
        <div class="mid">
          <b>{{ i.name }}</b>
          <div v-if="i.spec" class="muted">规格：{{ i.spec }}</div>
          <div class="price">¥{{ i.price }}</div>
          <div class="qty">
            <button @click="changeQty(i, -1)">−</button>
            <span>{{ i.quantity }}</span>
            <button @click="changeQty(i, 1)">+</button>
          </div>
        </div>
        <button class="del" @click="remove(i)">✕</button>
      </div>

      <div class="checkout-bar">
        <div class="sum">合计 <b class="price">¥{{ total.toFixed(2) }}</b></div>
        <button class="go" :disabled="!selectedItems.length" @click="openCheckout">
          结算({{ selectedItems.length }})
        </button>
      </div>
    </template>

    <!-- 结算弹窗 -->
    <div v-if="showCheckout" class="mask" @click.self="showCheckout = false">
      <div class="sheet">
        <h3>确认结算</h3>
        <p class="muted">共 {{ selectedItems.length }} 种商品 · 商品合计 ¥{{ total.toFixed(2) }}</p>
        <div v-if="couponList.length" class="field">
          <label>优惠券（可选）</label>
          <div class="chips">
            <button class="chip" :class="{ on: !selectedCoupon }" @click="selectedCoupon = ''">不使用</button>
            <button v-for="c in couponList" :key="c.id" class="chip"
                    :class="{ on: String(selectedCoupon) === String(c.id) }"
                    @click="selectedCoupon = c.id">¥{{ c.amount }} 券</button>
          </div>
        </div>
        <div class="field">
          <label>收货人</label>
          <input v-model="address.name" class="input" placeholder="收货人姓名" />
        </div>
        <div class="field">
          <label>手机号</label>
          <input v-model="address.phone" class="input" type="tel" maxlength="11" placeholder="11位手机号" />
        </div>
        <div class="field">
          <label>收货地址</label>
          <textarea v-model="address.address" class="input" rows="3" placeholder="详细地址"></textarea>
        </div>
        <router-link to="/address-book" class="link" @click="showCheckout = false">从地址簿选择 →</router-link>
        <p class="muted pay-line">应付 <b class="price">¥{{ payable }}</b></p>
        <button class="go full" :disabled="checking" @click="submit">{{ checking ? '提交中…' : '提交订单' }}</button>
        <button class="cancel" @click="showCheckout = false">取消</button>
      </div>
    </div>

    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.count { font-size: 13px; color: #6b7280; font-weight: 400; }
.cart-row { display: flex; align-items: center; gap: 8px; padding: 10px; }
.chk input { width: 18px; height: 18px; accent-color: #2563eb; }
.thumb { width: 64px; height: 64px; border-radius: 8px; object-fit: cover; flex-shrink: 0; }
.thumb.emoji { display: flex; align-items: center; justify-content: center; font-size: 30px; }
.mid { flex: 1; min-width: 0; }
.mid b { font-size: 14px; display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.price { color: #dc2626; font-weight: 700; }
.qty { display: inline-flex; align-items: center; gap: 10px; margin-top: 6px; }
.qty button { width: 24px; height: 24px; border: 1px solid #e5e7eb; border-radius: 6px; background: #fff; }
.qty span { font-size: 14px; min-width: 20px; text-align: center; }
.del { align-self: flex-start; color: #9ca3af; font-size: 16px; padding: 2px 6px; }
.checkout-bar {
  position: sticky; bottom: 60px; display: flex; justify-content: space-between; align-items: center;
  background: #fff; border: 1px solid #eef0f4; border-radius: 12px; padding: 12px 14px; margin-top: 14px;
}
.sum { font-size: 14px; }
.go { background: #2563eb; color: #fff; border-radius: 20px; padding: 8px 20px; font-size: 14px; }
.go:disabled { opacity: .5; }
.mask { position: fixed; inset: 0; background: rgba(15,23,42,.55); display: flex; align-items: flex-end; z-index: 50; }
.sheet {
  width: 100%; max-width: 480px; margin: 0 auto;
  background: #fff; border-radius: 18px 18px 0 0;
  padding: 20px 18px calc(20px + env(safe-area-inset-bottom));
}
.sheet h3 { text-align: center; margin-bottom: 10px; }
.field { margin-bottom: 10px; }
.field label { display: block; font-size: 12px; color: #6b7280; margin-bottom: 4px; }
.input { width: 100%; border: 1px solid #e5e7eb; border-radius: 8px; padding: 9px 11px; font-size: 14px; resize: none; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chip { border: 1px solid #e5e7eb; background: #fff; color: #6b7280; border-radius: 16px; padding: 5px 12px; font-size: 13px; }
.chip.on { border-color: #e11d48; background: #fff1f2; color: #e11d48; }
.link { display: inline-block; font-size: 12px; color: #2563eb; margin: 4px 0 10px; }
.pay-line { text-align: center !important; font-size: 14px; margin-bottom: 12px !important; }
.go.full { width: 100%; height: 44px; }
.cancel { width: 100%; height: 38px; border-radius: 19px; background: #f3f4f6; color: #6b7280; margin-top: 8px; }
</style>
