<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import api from '../api'
import { geocode } from '../amap'
import SwitchBar from '../components/SwitchBar.vue'

const groupItems = [
  { label: '网点', ico: '🏪', path: '/branches' },
  { label: '商城', ico: '🛍️', path: '/mall' },
]

const products = ref([])
const toast = ref('')
const buying = ref(0)
const myOrders = ref([])

// 搜索 / 筛选 / 排序
const keyword = ref('')
const priceMin = ref('')
const priceMax = ref('')
const sort = ref('default')
const SORTS = [
  { key: 'default', label: '默认' },
  { key: 'sales', label: '销量' },
  { key: 'price_asc', label: '价格↑' },
  { key: 'price_desc', label: '价格↓' },
]
const cartCount = ref(0)
async function loadCartCount() {
  try { cartCount.value = (await api.get('/shop/cart')).count || 0 } catch { cartCount.value = 0 }
}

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
// 下单可选优惠券（仅待使用的券）
const coupons = ref([])
const selectedCoupon = ref('')
async function loadCoupons() {
  try {
    coupons.value = (await api.get('/points/coupons')).filter(c => c.status === 'unused')
  } catch { coupons.value = [] }
}
const couponAmount = computed(() => {
  const c = coupons.value.find(x => String(x.id) === String(selectedCoupon.value))
  return c ? Number(c.amount) : 0
})

const payModal = ref(false)
const payProduct = ref(null)
const payOrder = ref(null)      // { order_id, amount }
const payMethod = ref('wechat')
const payQr = ref('')
const payStep = ref('pick')     // pick=选支付方式 / qr=扫码付款 / done=已提交
const payBusy = ref(false)
const myPays = ref([])

// 收货信息填写弹窗（姓名/电话/地址自动记忆到本机）
const addrModal = ref(false)
const addrProduct = ref(null)
const buyQty = ref(1)
const buySpec = ref('')
const ADDR_KEY = 'wuliu_receiver'
const receiver = ref({ name: '', phone: '', address: '' })
const geoStatus = ref('')   // 地址解析提示
let geoPos = null           // 当前地址解析出的经纬度
try {
  const saved = JSON.parse(localStorage.getItem(ADDR_KEY) || '{}')
  receiver.value = { name: saved.name || '', phone: saved.phone || '', address: saved.address || '' }
  if (Number.isFinite(saved.lng) && Number.isFinite(saved.lat)) geoPos = { lng: saved.lng, lat: saved.lat }
} catch { /* 忽略旧数据格式 */ }

// 地址变化时实时解析定位（带 400ms 防抖），解析结果随地址一起记忆
watch(() => receiver.value.address, (addr) => {
  geoPos = null
  geoStatus.value = ''
  if (!addr || addr.length < 6) return
  clearTimeout(geoTimer)
  geoTimer = setTimeout(async () => {
    geoStatus.value = '正在定位…'
    try {
      const g = await geocode(addr)
      if (g && receiver.value.address === addr) {
        geoPos = { lng: g.lng, lat: g.lat }
        geoStatus.value = '已定位：' + g.address
      } else {
        geoStatus.value = '地址未能精确定位，将按城市估算路线'
      }
    } catch {
      geoStatus.value = '地址未能精确定位，将按城市估算路线'
    }
  }, 400)
})
let geoTimer = null

// 商品详情弹窗
const detail = ref(null)
const detailStats = ref(null)
const bannerIdx = ref(0)
const reviewRating = ref(5)
const reviewContent = ref('')
const reviewOrderId = ref(null)
const reviewImages = ref([])
async function pickReviewImages(ev) {
  const files = Array.from(ev.target.files || []).slice(0, 6)
  for (const f of files) {
    if (reviewImages.value.length >= 9) break
    const fd = new FormData(); fd.append('file', f)
    try {
      const r = await api.post('/reviews/upload', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
      reviewImages.value.push(r.url)
    } catch (e) { toastMsg(e.message) }
  }
  ev.target.value = ''
}
async function openDetail(p) {
  detail.value = p
  bannerIdx.value = 0
  detailStats.value = null
  try { detailStats.value = await api.get(`/mobile/products/${p.id}/stats`) } catch { /* 忽略 */ }
}
// 轮播图：后台上传的图优先，没有则回退到商品主图
const detailBanners = computed(() => {
  const list = detail.value?.banners || []
  return list.length ? list : (detail.value?.image ? [detail.value.image] : [])
})
function switchBanner(i) {
  const n = detailBanners.value.length
  bannerIdx.value = ((i % n) + n) % n
}
const reviewableOrders = computed(() => myOrders.value.filter(o =>
  o.product_id === detail.value?.id &&
  (o.paid || ['picked', 'transit', 'delivered'].includes(o.status)) &&
  !(detailStats.value?.reviews || []).some(r => r.order_id === o.id)
))
async function submitReview() {
  if (!reviewOrderId.value) { toastMsg('请选择要评价的订单'); return }
  if (!reviewContent.value.trim()) { toastMsg('请填写评价内容'); return }
  try {
    await api.post('/reviews', {
      order_id: reviewOrderId.value, target_type: 'product',
      target_id: detail.value.id, rating: reviewRating.value,
      content: reviewContent.value.trim(), images: reviewImages.value.slice(),
    })
    reviewContent.value = ''
    reviewImages.value = []
    reviewOrderId.value = null
    detailStats.value = await api.get(`/mobile/products/${detail.value.id}/stats`)
    toastMsg('评价已发布')
  } catch (e) { toastMsg(e.message) }
}
function buyFromDetail() {
  const p = detail.value
  detail.value = null
  buy(p)
}

async function load() {
  const params = {}
  if (keyword.value.trim()) params.keyword = keyword.value.trim()
  if (priceMin.value !== '') params.min_price = Number(priceMin.value)
  if (priceMax.value !== '') params.max_price = Number(priceMax.value)
  if (sort.value !== 'default') params.sort = sort.value
  products.value = await api.get('/mobile/products', { params })
  refreshPays()
  loadCartCount()
  handleAliReturn()
}
let searchTimer = null
watch([keyword, priceMin, priceMax, sort], () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(load, 300)
})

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
onMounted(() => {
  // 从地址簿返回：套用选中的地址
  const picked = sessionStorage.getItem('pick_address')
  if (picked) {
    try {
      const a = JSON.parse(picked)
      receiver.value = { name: a.receiver_name, phone: a.phone, address: a.address }
      if (a.lng != null && a.lat != null) geoPos = { lng: a.lng, lat: a.lat }
    } catch { /* ignore */ }
    sessionStorage.removeItem('pick_address')
  }
  load()
})

function buy(p) {
  addrProduct.value = p
  buyQty.value = 1
  buySpec.value = ''
  selectedCoupon.value = ''
  loadCoupons()
  addrModal.value = true
}

async function addToCart(p) {
  try {
    await api.post('/shop/cart', { product_id: p.id, quantity: buyQty.value || 1, spec: buySpec.value })
    toastMsg('已加入购物车')
    loadCartCount()
  } catch (e) { toastMsg(e.message) }
}

// 可用规格：从商品 detail 无法结构化，演示提供通用规格选项，用户也可自定义
const SPEC_PRESETS = ['标准款', '升级款', '礼盒装']

async function submitBuy() {
  const info = {
    name: receiver.value.name.trim(),
    phone: receiver.value.phone.trim(),
    address: receiver.value.address.trim(),
  }
  if (!info.name) { toastMsg('请填写收货人姓名'); return }
  if (!/^1[3-9]\d{9}$/.test(info.phone)) { toastMsg('请填写正确的11位手机号'); return }
  if (!info.address) { toastMsg('请填写收货地址'); return }
  // 提交前再解析一次，确保地址刚改完也能拿到坐标；发货仓坐标同步解析
  geoStatus.value = '正在定位…'
  let dest = geoPos
  let origin = null
  try {
    const p0 = addrProduct.value
    const [d, o] = await Promise.all([
      geocode(info.address),
      geocode(p0?.ship_from_address || '浙江省杭州市萧山区物流大道1号'),
    ])
    dest = d || dest
    origin = o
  } catch { /* 定位失败仍可下单，后端按城市估算 */ }
  geoStatus.value = ''
  localStorage.setItem(ADDR_KEY, JSON.stringify({
    ...info, lng: dest?.lng, lat: dest?.lat,
  }))
  const p = addrProduct.value
  buying.value = p.id
  addrModal.value = false
  try {
    const data = await api.post(`/mobile/buy/${p.id}`, {
      receiver_name: info.name,
      receiver_phone: info.phone,
      address: info.address,
      dest_lng: dest?.lng, dest_lat: dest?.lat,
      origin_lng: origin?.lng, origin_lat: origin?.lat,
      coupon_id: selectedCoupon.value || null,
      quantity: buyQty.value,
      spec: buySpec.value,
    })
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
      <h1>智运商城
        <router-link to="/cart" class="cart-link">🛒<i v-if="cartCount" class="cart-badge">{{ cartCount > 99 ? '99+' : cartCount }}</i></router-link>
      </h1>
      <p>真实扫码付款 · 后台审核通过后立即派发货物</p>
      <SwitchBar :items="groupItems" active="/mall" />
    </div>

    <!-- 搜索 + 筛选 + 排序 -->
    <div class="search-bar">
      <input v-model="keyword" class="search-input" placeholder="🔍 搜索商品名称 / 描述" />
      <button v-if="keyword" class="clear" @click="keyword = ''">✕</button>
    </div>
    <div class="filters">
      <input v-model="priceMin" class="price-input" type="number" min="0" placeholder="最低价" />
      <span class="tilde">~</span>
      <input v-model="priceMax" class="price-input" type="number" min="0" placeholder="最高价" />
      <div class="sorts">
        <button v-for="s in SORTS" :key="s.key" :class="{ on: sort === s.key }" @click="sort = s.key">{{ s.label }}</button>
      </div>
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
        <div v-if="p.sales" class="sales">已售 {{ p.sales }}</div>
      </div>
    </div>
    <div v-if="!products.length" class="empty">没有符合条件的商品，试试调整搜索或筛选</div>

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
        <!-- 轮播图：后台上传，APP 只读展示 -->
        <div v-if="detailBanners.length" class="d-banner">
          <img class="d-img" :src="detailBanners[bannerIdx]" :alt="detail.name" />
          <div v-if="detailBanners.length > 1" class="d-dots">
            <span v-for="(u, i) in detailBanners" :key="i"
                  :class="{ on: i === bannerIdx }" @click="switchBanner(i)"></span>
          </div>
        </div>
        <div v-else class="d-img d-emoji" :style="{ background: detail.color }">{{ detail.emoji }}</div>
        <div class="d-head">
          <b class="d-name">{{ detail.name }}</b>
          <span class="price d-price">¥{{ detail.price }}</span>
        </div>
        <p class="muted d-desc">{{ detail.desc }}</p>
        <div class="d-ship">📦 发货地：{{ detail.ship_from }} · {{ detail.ship_from_address }}</div>
        <div v-if="detail.detail" class="d-detail">
          <b class="d-sec">商品介绍</b>
          <p v-for="(para, i) in (detail.detail || '').split('\n').filter(x => x.trim())" :key="i" class="d-para">{{ para }}</p>
        </div>
        <div class="d-points">
          <span class="d-tag">正品保障</span><span class="d-tag">发货可查</span><span class="d-tag">微信/支付宝</span>
        </div>
        <div class="d-stats">
          <b class="d-sec">订单评价</b>
          <span v-if="detailStats">已有 {{ detailStats.order_count }} 人下单 · {{ detailStats.review_count }} 条评价<template v-if="detailStats.review_count"> · {{ detailStats.average_rating }} 分</template></span>
          <span v-else class="muted">统计加载中…</span>
        </div>
        <div v-if="detailStats?.reviews?.length" class="d-reviews">
          <div v-for="r in detailStats.reviews" :key="r.id" class="d-review">
            <div><b>{{ r.reviewer }}</b> <span class="stars">{{ '★'.repeat(r.rating) }}{{ '☆'.repeat(5 - r.rating) }}</span> <span class="good" v-if="r.positive">好评</span></div>
            <div class="muted">{{ r.content }} · {{ r.created_at }}</div>
            <div v-if="r.images?.length" class="review-imgs">
              <img v-for="(u, i) in r.images" :key="i" :src="u" alt="评价图" />
            </div>
          </div>
        </div>
        <div v-else class="muted d-none">暂无评价，下单后可发表评论</div>
        <div v-if="reviewableOrders.length" class="d-review-form">
          <b class="d-sec">发表评价</b>
          <select v-model.number="reviewOrderId">
            <option :value="null">选择已购买订单</option>
            <option v-for="o in reviewableOrders" :key="o.id" :value="o.id">{{ o.order_no }}</option>
          </select>
          <select v-model.number="reviewRating">
            <option v-for="n in 5" :key="n" :value="n">{{ n }} 分</option>
          </select>
          <textarea v-model="reviewContent" rows="2" placeholder="说说商品怎么样…"></textarea>
          <input type="file" accept="image/*" multiple class="review-file" @change="pickReviewImages" />
          <div v-if="reviewImages.length" class="review-imgs">
            <img v-for="(u, i) in reviewImages" :key="i" :src="u" alt="评价图" />
          </div>
          <button class="ghost" @click="submitReview">提交评价</button>
        </div>
        <button class="m-btn" @click="buyFromDetail">立即购买</button>
        <button class="ghost" @click="detail = null">关闭</button>
      </div>
    </div>

    <!-- 收货信息填写弹窗 -->
    <div v-if="addrModal" class="mask" @click.self="addrModal = false">
      <div class="sheet">
        <h3>填写收货信息</h3>
        <p class="muted">{{ addrProduct?.name }} · 单价 <b class="price">¥{{ addrProduct?.price }}</b></p>
        <div class="addr-field">
          <label>规格（可选）</label>
          <div class="coupon-pick">
            <button v-for="sp in SPEC_PRESETS" :key="sp" class="chip"
                    :class="{ on: buySpec === sp }" @click="buySpec = buySpec === sp ? '' : sp">{{ sp }}</button>
          </div>
        </div>
        <div class="addr-field">
          <label>购买数量</label>
          <div class="qty-pick">
            <button @click="buyQty = Math.max(1, buyQty - 1)">−</button>
            <span>{{ buyQty }}</span>
            <button @click="buyQty = Math.min(addrProduct?.stock || 99, buyQty + 1)">+</button>
            <small>库存 {{ addrProduct?.stock }}</small>
          </div>
        </div>
        <div v-if="coupons.length" class="addr-field">
          <label>使用优惠券（可选）</label>
          <div class="coupon-pick">
            <button class="chip" :class="{ on: !selectedCoupon }" @click="selectedCoupon = ''">不使用</button>
            <button v-for="c in coupons" :key="c.id" class="chip"
                    :class="{ on: String(selectedCoupon) === String(c.id) }"
                    @click="selectedCoupon = c.id">¥{{ c.amount }} 券</button>
          </div>
          <p v-if="couponAmount" class="muted addr-tip">已抵扣 ¥{{ couponAmount }}</p>
        </div>
        <p class="muted addr-tip">应付 <b class="price">¥{{ Math.max(0.01, (addrProduct?.price || 0) * buyQty - couponAmount).toFixed(2) }}</b>（{{ buyQty }} 件）</p>
        <router-link to="/address-book" class="pick-addr">从地址簿选择 →</router-link>
        <div class="addr-field">
          <label>收货人姓名</label>
          <input v-model="receiver.name" class="addr-input" placeholder="请输入收货人姓名" />
        </div>
        <div class="addr-field">
          <label>联系电话</label>
          <input v-model="receiver.phone" class="addr-input" type="tel" maxlength="11" placeholder="用于到货通知的11位手机号" />
        </div>
        <div class="addr-field">
          <label>收货地址</label>
          <textarea v-model="receiver.address" class="addr-input" rows="3"
                    placeholder="请输入详细地址，如：xx省xx市xx区xx路xx号"></textarea>
        </div>
        <p v-if="geoStatus" class="muted addr-tip geo-tip">{{ geoStatus }}</p>
        <p class="muted addr-tip">信息会同步到后台，货物到达后用于通知收货人</p>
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
          <p class="muted">系统核验到账后自动派发，异常订单由人工核实<br/>可在「快递」页查看物流，审核结果见下方支付记录</p>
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
.addr-field { margin-bottom: 12px; text-align: left; }
.addr-field label { display: block; font-size: 12px; color: #6b7280; margin-bottom: 5px; }
.addr-input {
  width: 100%; border: 1px solid #e5e7eb; border-radius: 10px;
  padding: 10px 12px; font-size: 14px; resize: none;
}
.addr-input:focus { outline: none; border-color: #2563eb; }
.addr-tip { text-align: center !important; margin-bottom: 12px !important; }
.coupon-pick { display: flex; flex-wrap: wrap; gap: 6px; }
.coupon-pick .chip { border: 1px solid #e5e7eb; background: #fff; color: #6b7280; border-radius: 16px; padding: 5px 12px; font-size: 13px; }
.coupon-pick .chip.on { border-color: #e11d48; background: #fff1f2; color: #e11d48; }
/* 购物车入口 */
.cart-link { float: right; position: relative; font-size: 20px; text-decoration: none; }
.cart-badge { position: absolute; top: -6px; right: -10px; min-width: 16px; height: 16px; padding: 0 4px; background: #f5222d; color: #fff; border-radius: 8px; font-size: 10px; font-style: normal; line-height: 16px; text-align: center; }
/* 搜索/筛选/排序 */
.search-bar { position: relative; margin-bottom: 10px; }
.search-input { width: 100%; height: 40px; border: 1px solid #e5e7eb; border-radius: 20px; padding: 0 38px 0 16px; font-size: 14px; background: #fff; }
.search-input:focus { outline: none; border-color: #2563eb; }
.clear { position: absolute; right: 12px; top: 10px; color: #9ca3af; font-size: 14px; }
.filters { display: flex; align-items: center; gap: 6px; margin-bottom: 12px; flex-wrap: wrap; }
.price-input { width: 78px; height: 30px; border: 1px solid #e5e7eb; border-radius: 8px; padding: 0 8px; font-size: 12px; }
.tilde { color: #9ca3af; }
.sorts { display: flex; gap: 4px; margin-left: auto; }
.sorts button { font-size: 11px; padding: 4px 8px; border-radius: 12px; background: #f3f4f6; color: #6b7280; }
.sorts button.on { background: #2563eb; color: #fff; }
.sales { font-size: 11px; color: #9ca3af; margin-top: 5px; }
.qty-pick { display: flex; align-items: center; gap: 12px; }
.qty-pick button { width: 28px; height: 28px; border: 1px solid #e5e7eb; border-radius: 8px; background: #fff; font-size: 16px; }
.qty-pick span { font-size: 15px; min-width: 20px; text-align: center; }
.qty-pick small { color: #9ca3af; font-size: 11px; }
.pick-addr { display: inline-block; font-size: 12px; color: #2563eb; margin: -4px 0 12px; }

/* 商品详情弹窗 */
.prod { cursor: pointer; }
.detail { text-align: center; }
.d-img {
  width: 100%; aspect-ratio: 1/1; object-fit: cover;
  border-radius: 12px; background: #f3f4f6;
}
.d-banner { position: relative; margin-bottom: 12px; }
.d-dots { display: flex; justify-content: center; gap: 6px; margin-top: 8px; }
.d-dots span { width: 7px; height: 7px; border-radius: 50%; background: #d1d5db; cursor: pointer; }
.d-dots span.on { background: #2563eb; width: 16px; border-radius: 4px; }
.d-emoji { display: flex; align-items: center; justify-content: center; font-size: 64px; margin-bottom: 12px; }
.d-head { display: flex; justify-content: space-between; align-items: center; text-align: left; }
.d-name { font-size: 16px; }
.d-price { font-size: 20px; }
.d-desc { text-align: left; margin: 6px 0 10px; }
.d-ship {
  text-align: left; font-size: 12px; color: #b45309;
  background: #fffbeb; border-radius: 6px; padding: 7px 10px; margin-bottom: 12px;
}
.d-detail { text-align: left; margin-bottom: 12px; }
.geo-tip { color: #16a34a !important; }
.d-sec { display: block; font-size: 14px; margin-bottom: 6px; }
.d-para { font-size: 13px; color: #4b5563; line-height: 1.8; margin-bottom: 8px; }
.d-points { display: flex; gap: 8px; margin-bottom: 16px; }
.d-tag { background: #f0f5ff; color: #2563eb; font-size: 12px; padding: 4px 10px; border-radius: 6px; }
.d-stats { text-align: left; font-size: 13px; margin-bottom: 8px; }
.d-stats .d-sec { margin-bottom: 2px; }
.d-reviews { text-align: left; max-height: 180px; overflow-y: auto; margin-bottom: 10px; }
.d-review { padding: 8px 10px; border-radius: 8px; background: #f9fafb; margin-bottom: 6px; font-size: 13px; }
.d-review .muted { font-size: 12px; text-align: left; margin: 3px 0 0; }
.stars { color: #f59e0b; }
.good { color: #16a34a; font-size: 12px; }
.d-none { text-align: left; font-size: 13px; margin-bottom: 10px; }
.d-review-form { text-align: left; background: #f9fafb; padding: 10px; border-radius: 8px; margin-bottom: 12px; }
.d-review-form select, .d-review-form textarea { width: 100%; margin-bottom: 8px; border: 1px solid #e5e7eb; border-radius: 6px; padding: 6px 8px; font-size: 13px; }
.d-review-form select { width: 60%; }
.review-file { width: 100%; font-size: 11px; margin-bottom: 8px; }
.review-imgs { display: flex; gap: 6px; flex-wrap: wrap; margin: 6px 0; }
.review-imgs img { width: 52px; height: 52px; object-fit: cover; border-radius: 6px; }
</style>
