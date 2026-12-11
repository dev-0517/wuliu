<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api'
import { geocode } from '../amap'

const router = useRouter()
const list = ref([])
const toast = ref('')
const editing = ref(false)
const form = reactive({ id: 0, label: '家', receiver_name: '', phone: '', address: '', lng: null, lat: null, is_default: 0 })
let geoPos = null

function msg(m) { toast.value = m; setTimeout(() => toast.value = '', 2200) }
async function load() {
  try { list.value = await api.get('/shop/addresses') } catch (e) { msg(e.message) }
}
onMounted(load)

function add() {
  Object.assign(form, { id: 0, label: '家', receiver_name: '', phone: '', address: '', lng: null, lat: null, is_default: 0 })
  geoPos = null
  editing.value = true
}
function edit(a) {
  Object.assign(form, { id: a.id, label: a.label, receiver_name: a.receiver_name, phone: a.phone,
    address: a.address, lng: a.lng, lat: a.lat, is_default: a.is_default })
  geoPos = (a.lng != null && a.lat != null) ? { lng: a.lng, lat: a.lat } : null
  editing.value = true
}

async function save() {
  if (!form.receiver_name.trim()) { msg('请填写收货人'); return }
  if (!/^1[3-9]\d{9}$/.test(form.phone.trim())) { msg('请填写正确的手机号'); return }
  if (!form.address.trim()) { msg('请填写详细地址'); return }
  try {
    if (!geoPos && form.address.length >= 6) {
      try { geoPos = await geocode(form.address) } catch { /* ignore */ }
    }
    const payload = { label: form.label, receiver_name: form.receiver_name.trim(),
      phone: form.phone.trim(), address: form.address.trim(),
      lng: geoPos?.lng ?? form.lng, lat: geoPos?.lat ?? form.lat,
      is_default: form.is_default }
    if (form.id) await api.put(`/shop/addresses/${form.id}`, payload)
    else await api.post('/shop/addresses', payload)
    editing.value = false
    msg('已保存'); await load()
  } catch (e) { msg(e.message) }
}

async function setDefault(a) {
  try { await api.post(`/shop/addresses/${a.id}/default`); msg('已设为默认'); await load() }
  catch (e) { msg(e.message) }
}
async function remove(a) {
  try { await api.delete(`/shop/addresses/${a.id}`); msg('已删除'); await load() }
  catch (e) { msg(e.message) }
}
function pick(a) {
  sessionStorage.setItem('pick_address', JSON.stringify(a))
  router.back()
}
</script>

<template>
  <div class="page">
    <div class="hero" @click="router.back()">← 返回</div>
    <div class="sec-head"><b>收货地址簿</b><button class="add" @click="add">+ 新增</button></div>

    <div v-if="!list.length" class="empty">还没有地址，点击右上角新增</div>
    <div v-for="a in list" :key="a.id" class="card addr-card" @click="pick(a)">
      <div class="top">
        <span class="label">{{ a.label }}</span>
        <span v-if="a.is_default" class="def">默认</span>
      </div>
      <b>{{ a.receiver_name }} <span class="muted">{{ a.masked_phone }}</span></b>
      <div class="muted detail">{{ a.address }}</div>
      <div class="ops" @click.stop>
        <button v-if="!a.is_default" @click="setDefault(a)">设为默认</button>
        <button @click="edit(a)">编辑</button>
        <button class="danger" @click="remove(a)">删除</button>
      </div>
    </div>

    <div v-if="editing" class="mask" @click.self="editing = false">
      <div class="sheet">
        <h3>{{ form.id ? '编辑地址' : '新增地址' }}</h3>
        <div class="field">
          <label>标签</label>
          <div class="chips">
            <button v-for="t in ['家','公司','学校','其他']" :key="t" class="chip"
                    :class="{ on: form.label === t }" @click="form.label = t">{{ t }}</button>
          </div>
        </div>
        <div class="field"><label>收货人</label><input v-model="form.receiver_name" class="input" /></div>
        <div class="field"><label>手机号</label><input v-model="form.phone" class="input" type="tel" maxlength="11" /></div>
        <div class="field"><label>详细地址</label><textarea v-model="form.address" class="input" rows="3"></textarea></div>
        <label class="def-check"><input type="checkbox" v-model="form.is_default" :true-value="1" :false-value="0" /> 设为默认地址</label>
        <button class="save" @click="save">保存</button>
        <button class="cancel" @click="editing = false">取消</button>
      </div>
    </div>

    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.sec-head { display: flex; justify-content: space-between; align-items: center; margin: 4px 2px 10px; }
.add { color: #2563eb; font-size: 14px; font-weight: 600; }
.addr-card { padding: 12px 14px; margin-bottom: 8px; }
.top { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.label { background: #eef2ff; color: #4f46e5; font-size: 12px; padding: 2px 9px; border-radius: 10px; }
.def { background: #fef3c7; color: #b45309; font-size: 11px; padding: 2px 8px; border-radius: 10px; }
.detail { margin-top: 4px; font-size: 13px; }
.ops { display: flex; gap: 16px; margin-top: 10px; padding-top: 8px; border-top: 1px solid #f3f4f6; }
.ops button { color: #2563eb; font-size: 12px; }
.ops button.danger { color: #dc2626; }
.mask { position: fixed; inset: 0; background: rgba(15,23,42,.55); display: flex; align-items: flex-end; z-index: 50; }
.sheet { width: 100%; max-width: 480px; margin: 0 auto; background: #fff; border-radius: 18px 18px 0 0; padding: 20px 18px calc(20px + env(safe-area-inset-bottom)); }
.sheet h3 { text-align: center; margin-bottom: 14px; }
.field { margin-bottom: 12px; }
.field label { display: block; font-size: 12px; color: #6b7280; margin-bottom: 5px; }
.input { width: 100%; border: 1px solid #e5e7eb; border-radius: 8px; padding: 9px 11px; font-size: 14px; resize: none; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chip { border: 1px solid #e5e7eb; background: #fff; border-radius: 16px; padding: 5px 14px; font-size: 13px; }
.chip.on { border-color: #4f46e5; background: #eef2ff; color: #4f46e5; }
.def-check { display: flex; align-items: center; gap: 6px; font-size: 13px; margin: 8px 0 14px; }
.save { width: 100%; height: 44px; border-radius: 22px; background: #2563eb; color: #fff; font-size: 15px; }
.cancel { width: 100%; height: 38px; border-radius: 19px; background: #f3f4f6; color: #6b7280; margin-top: 8px; }
</style>
