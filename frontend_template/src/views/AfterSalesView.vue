<script setup>
import { onMounted, ref } from 'vue'
import api from '../api'

const rows = ref([])
const toast = ref('')
const filter = ref('all')
const detail = ref(null)
const note = ref('')
const busy = ref(0)
const preview = ref('')

const STATUS = {
  pending: { label: '待处理', cls: 's-pending' },
  approved: { label: '已通过', cls: 's-approved' },
  rejected: { label: '已驳回', cls: 's-rejected' },
  completed: { label: '已完成', cls: 's-completed' },
}
const KIND = { refund: '仅退款', return: '退货退款', exchange: '换货' }

function msg(m) { toast.value = m; setTimeout(() => toast.value = '', 2600) }

async function load() {
  try {
    const url = filter.value === 'all' ? '/shop/admin/aftersales' : `/shop/admin/aftersales?status=${filter.value}`
    rows.value = await api.get(url)
  } catch (e) { msg(e.message) }
}
onMounted(load)

function open(r) { detail.value = r; note.value = '' }

async function review(action) {
  if (!detail.value) return
  busy.value = detail.value.id
  try {
    const d = await api.post(`/shop/admin/aftersales/${detail.value.id}/review`, { action, note: note.value })
    msg(d.message)
    detail.value = null
    await load()
  } catch (e) { msg(e.message) } finally { busy.value = 0 }
}
async function complete(r) {
  busy.value = r.id
  try {
    const d = await api.post(`/shop/admin/aftersales/${r.id}/complete`, {})
    msg(d.message); await load()
  } catch (e) { msg(e.message) } finally { busy.value = 0 }
}
</script>

<template>
  <div>
    <div class="toolbar">
      <select v-model="filter" @change="load">
        <option value="all">全部售后</option>
        <option value="pending">待处理</option>
        <option value="approved">已通过</option>
        <option value="rejected">已驳回</option>
        <option value="completed">已完成</option>
      </select>
      <span class="muted">售后工单驱动退款、退货与逆向物流</span>
    </div>

    <table class="tbl">
      <thead>
        <tr><th>售后单</th><th>订单</th><th>用户</th><th>类型</th><th>金额</th><th>原因</th><th>状态</th><th>操作</th></tr>
      </thead>
      <tbody>
        <tr v-for="r in rows" :key="r.id">
          <td>#{{ r.id }}<div class="muted sm">{{ r.created_at }}</div></td>
          <td>{{ r.order_no }}<div class="muted sm">{{ r.goods }}</div></td>
          <td>{{ r.buyer }}<div class="muted sm">{{ r.username }}</div></td>
          <td>{{ KIND[r.kind] || r.kind }}</td>
          <td class="amount">¥{{ r.amount.toFixed(2) }}</td>
          <td class="reason">{{ r.reason }}</td>
          <td><span class="status" :class="STATUS[r.status]?.cls">{{ STATUS[r.status]?.label || r.status }}</span></td>
          <td>
            <button v-if="r.status === 'pending'" class="op primary" @click="open(r)">审核</button>
            <button v-else-if="r.status === 'approved'" class="op primary" :disabled="busy === r.id" @click="complete(r)">完成退款</button>
            <span v-else class="muted">—</span>
          </td>
        </tr>
        <tr v-if="!rows.length"><td colspan="8" class="empty">暂无售后工单</td></tr>
      </tbody>
    </table>

    <!-- 审核弹窗 -->
    <div v-if="detail" class="mask" @click.self="detail = null">
      <div class="dialog">
        <h3>售后审核 #{{ detail.id }}</h3>
        <div class="info">
          <p><b>订单：</b>{{ detail.order_no }} · {{ detail.goods }}</p>
          <p><b>用户：</b>{{ detail.buyer }}（{{ detail.username }}）</p>
          <p><b>类型：</b>{{ KIND[detail.kind] || detail.kind }} · 申请退款 <b class="amount">¥{{ detail.amount.toFixed(2) }}</b></p>
          <p><b>原因：</b>{{ detail.reason }}</p>
        </div>
        <div v-if="detail.images?.length" class="imgs">
          <img v-for="(u, i) in detail.images" :key="i" :src="u" alt="凭证" @click="preview = u" />
        </div>
        <label class="lbl">处理说明</label>
        <textarea v-model="note" rows="2" placeholder="填写审核说明（可选）"></textarea>
        <div class="btns">
          <button class="btn reject" :disabled="busy" @click="review('reject')">驳回</button>
          <button class="btn approve" :disabled="busy" @click="review('approve')">通过并退款/退货</button>
          <button class="btn ghost" @click="detail = null">取消</button>
        </div>
      </div>
    </div>

    <!-- 凭证大图 -->
    <div v-if="preview" class="mask" @click.self="preview = ''">
      <img :src="preview" class="preview" alt="凭证大图" />
    </div>

    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.toolbar { display: flex; align-items: center; gap: 14px; margin-bottom: 14px; }
.toolbar select { padding: 7px 12px; border: 1px solid var(--border, #e2e8f0); border-radius: 8px; background: #fff; }
.muted { color: #94a3b8; font-size: 12px; }
.sm { font-size: 11px; }
.tbl { width: 100%; border-collapse: collapse; background: #fff; border-radius: 10px; overflow: hidden; }
.tbl th { background: var(--accent-soft, #f1f5ff); color: #475569; font-size: 12px; text-align: left; padding: 10px 12px; }
.tbl td { padding: 10px 12px; border-top: 1px solid #f1f5f9; font-size: 13px; vertical-align: middle; }
.amount { color: #dc2626; font-weight: 700; }
.reason { max-width: 240px; }
.status { padding: 2px 10px; border-radius: 10px; font-size: 12px; background: #f1f5f9; color: #64748b; white-space: nowrap; }
.status.s-pending { background: #fef3c7; color: #b45309; }
.status.s-approved { background: #dcfce7; color: #16a34a; }
.status.s-rejected { background: #fee2e2; color: #dc2626; }
.status.s-completed { background: #dbeafe; color: #2563eb; }
.op { border-radius: 6px; padding: 5px 12px; font-size: 12px; }
.op.primary { background: var(--accent, #2563eb); color: #fff; }
.op:disabled { opacity: .5; }
.empty { text-align: center; color: #94a3b8; padding: 30px; }
.mask { position: fixed; inset: 0; background: rgba(15,23,42,.5); display: flex; align-items: center; justify-content: center; z-index: 100; }
.dialog { width: min(460px, 92vw); background: #fff; border-radius: 14px; padding: 22px; }
.dialog h3 { margin-bottom: 14px; font-size: 16px; }
.info p { font-size: 13px; margin-bottom: 8px; color: #475569; }
.imgs { display: flex; gap: 8px; flex-wrap: wrap; margin: 10px 0; }
.imgs img { width: 64px; height: 64px; object-fit: cover; border-radius: 6px; cursor: pointer; }
.lbl { display: block; font-size: 12px; color: #64748b; margin: 12px 0 6px; }
.dialog textarea { width: 100%; border: 1px solid #e2e8f0; border-radius: 8px; padding: 9px 11px; font-size: 13px; resize: none; }
.btns { display: flex; gap: 8px; margin-top: 16px; }
.btn { flex: 1; height: 38px; border-radius: 8px; font-size: 13px; color: #fff; }
.btn.approve { background: #16a34a; }
.btn.reject { background: #dc2626; }
.btn.ghost { background: #f1f5f9; color: #64748b; }
.btn:disabled { opacity: .5; }
.preview { max-width: 90vw; max-height: 90vh; border-radius: 10px; }
.toast { position: fixed; bottom: 30px; left: 50%; transform: translateX(-50%); background: #1f2937; color: #fff; padding: 10px 20px; border-radius: 20px; font-size: 13px; z-index: 200; }
</style>
