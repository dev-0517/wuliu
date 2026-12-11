<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api'

const router = useRouter()
const list = ref([])
const eligible = ref([])
const toast = ref('')
const applying = ref(false)
const form = ref({ order_id: '', kind: 'refund', reason: '', images: [] })

const KIND_LABEL = { refund: '仅退款', return: '退货退款', exchange: '换货' }
const STATUS_LABEL = { pending: '待处理', approved: '已通过', rejected: '已驳回', completed: '已完成' }

function msg(m) { toast.value = m; setTimeout(() => toast.value = '', 2400) }

async function load() {
  try {
    const [a, e] = await Promise.all([api.get('/shop/aftersales'), api.get('/shop/aftersales/eligible')])
    list.value = a; eligible.value = e
  } catch (err) { msg(err.message) }
}
onMounted(load)

function openApply() {
  form.value = { order_id: eligible.value[0]?.id || '', kind: 'refund', reason: '', images: [] }
  applying.value = true
}

async function pickImage(ev) {
  const files = Array.from(ev.target.files || []).slice(0, 6)
  for (const f of files) {
    if (form.value.images.length >= 9) break
    const fd = new FormData(); fd.append('file', f)
    try {
      const r = await api.post('/reviews/upload', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
      form.value.images.push(r.url)
    } catch (e) { msg(e.message) }
  }
  ev.target.value = ''
}

async function submit() {
  if (!form.value.order_id) { msg('请选择订单'); return }
  if (!form.value.reason.trim()) { msg('请填写售后原因'); return }
  try {
    await api.post('/shop/aftersales', {
      order_id: form.value.order_id, kind: form.value.kind,
      reason: form.value.reason.trim(), images: form.value.images,
    })
    applying.value = false
    msg('售后申请已提交'); await load()
  } catch (e) { msg(e.message) }
}

async function cancel(sid) {
  try { await api.post(`/shop/aftersales/${sid}/cancel`); msg('已撤回'); await load() }
  catch (e) { msg(e.message) }
}
</script>

<template>
  <div class="page">
    <div class="hero" @click="router.back()">← 返回</div>
    <div class="sec-head">
      <b>售后 / 退款</b>
      <button class="add" v-if="eligible.length" @click="openApply">+ 申请售后</button>
    </div>

    <div v-if="!list.length" class="empty">暂无售后申请。已签收/运输中的订单可申请退款、退货或换货</div>
    <div v-for="r in list" :key="r.id" class="card as-card">
      <div class="top">
        <b>{{ KIND_LABEL[r.kind] || r.kind }}</b>
        <span class="status" :class="r.status">{{ STATUS_LABEL[r.status] || r.status }}</span>
      </div>
      <div class="muted">{{ r.order_no }} · 申请金额 ¥{{ r.amount.toFixed(2) }}</div>
      <div class="reason">原因：{{ r.reason }}</div>
      <div v-if="r.images?.length" class="imgs">
        <img v-for="(u, i) in r.images" :key="i" :src="u" alt="凭证" />
      </div>
      <div v-if="r.handle_note" class="note">处理说明：{{ r.handle_note }}</div>
      <button v-if="r.status === 'pending'" class="cancel" @click="cancel(r.id)">撤回申请</button>
    </div>

    <div v-if="applying" class="mask" @click.self="applying = false">
      <div class="sheet">
        <h3>申请售后</h3>
        <div class="field">
          <label>选择订单</label>
          <select v-model="form.order_id" class="input">
            <option v-for="o in eligible" :key="o.id" :value="o.id">{{ o.order_no }} · {{ o.goods }}</option>
          </select>
        </div>
        <div class="field">
          <label>售后类型</label>
          <div class="chips">
            <button v-for="(label, k) in KIND_LABEL" :key="k" class="chip"
                    :class="{ on: form.kind === k }" @click="form.kind = k">{{ label }}</button>
          </div>
        </div>
        <div class="field">
          <label>原因说明</label>
          <textarea v-model="form.reason" class="input" rows="3" placeholder="请说明售后原因，如商品破损、与描述不符等"></textarea>
        </div>
        <div class="field">
          <label>上传凭证（选填）</label>
          <input type="file" accept="image/*" multiple @change="pickImage" />
          <div v-if="form.images.length" class="imgs">
            <img v-for="(u, i) in form.images" :key="i" :src="u" alt="凭证" />
          </div>
        </div>
        <button class="save" @click="submit">提交申请</button>
        <button class="cancel-btn" @click="applying = false">取消</button>
      </div>
    </div>

    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.sec-head { display: flex; justify-content: space-between; align-items: center; margin: 4px 2px 10px; }
.add { color: #2563eb; font-size: 14px; font-weight: 600; }
.as-card { padding: 12px 14px; margin-bottom: 8px; }
.top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
.status { font-size: 12px; padding: 2px 10px; border-radius: 10px; background: #f3f4f6; color: #6b7280; }
.status.pending { background: #fef3c7; color: #b45309; }
.status.approved { background: #dcfce7; color: #16a34a; }
.status.completed { background: #dbeafe; color: #2563eb; }
.status.rejected { background: #fee2e2; color: #dc2626; }
.reason { margin-top: 6px; font-size: 13px; }
.imgs { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 8px; }
.imgs img { width: 56px; height: 56px; border-radius: 6px; object-fit: cover; }
.note { margin-top: 8px; font-size: 12px; color: #b45309; background: #fffbeb; padding: 6px 10px; border-radius: 6px; }
.cancel { margin-top: 10px; font-size: 12px; color: #dc2626; }
.mask { position: fixed; inset: 0; background: rgba(15,23,42,.55); display: flex; align-items: flex-end; z-index: 50; }
.sheet { width: 100%; max-width: 480px; margin: 0 auto; background: #fff; border-radius: 18px 18px 0 0; padding: 20px 18px calc(20px + env(safe-area-inset-bottom)); max-height: 85vh; overflow-y: auto; }
.sheet h3 { text-align: center; margin-bottom: 14px; }
.field { margin-bottom: 12px; }
.field label { display: block; font-size: 12px; color: #6b7280; margin-bottom: 5px; }
.input { width: 100%; border: 1px solid #e5e7eb; border-radius: 8px; padding: 9px 11px; font-size: 14px; resize: none; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chip { border: 1px solid #e5e7eb; background: #fff; border-radius: 16px; padding: 5px 14px; font-size: 13px; }
.chip.on { border-color: #dc2626; background: #fff1f2; color: #dc2626; }
.save { width: 100%; height: 44px; border-radius: 22px; background: #2563eb; color: #fff; font-size: 15px; }
.cancel-btn { width: 100%; height: 38px; border-radius: 19px; background: #f3f4f6; color: #6b7280; margin-top: 8px; }
</style>
