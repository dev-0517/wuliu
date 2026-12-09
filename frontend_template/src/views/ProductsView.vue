<script setup>
import { onMounted, reactive, ref } from 'vue'
import api from '../api'

const items = ref([])
const error = ref('')
const busy = ref(false)
const form = reactive({
  name: '', emoji: '📦', desc: '', price: 0, stock: 999,
  color: '#e0f2fe', image: '', detail: '', banners: [],
})
const editing = ref(null)

async function load() {
  try { items.value = await api.get('/mobile/admin/products') }
  catch (e) { error.value = e.message }
}

async function upload(file, field) {
  if (!file) return
  const fd = new FormData()
  fd.append('file', file)
  busy.value = true
  try {
    const r = await api.post('/mobile/admin/products/upload', fd)
    if (field === 'banners') form.banners.push(r.url)
    else form.image = r.url
  } catch (e) { error.value = e.message }
  busy.value = false
}

function onFile(e, field) {
  upload(e.target.files?.[0], field)
  e.target.value = ''
}

function removeBanner(i) { form.banners.splice(i, 1) }

function edit(p) {
  editing.value = p.id
  Object.assign(form, {
    name: p.name, emoji: p.emoji || '📦', desc: p.desc || '', price: p.price,
    stock: p.stock, color: p.color || '#e0f2fe', image: p.image || '',
    detail: p.detail || '', banners: [...(p.banners || [])],
  })
}

function reset() {
  editing.value = null
  Object.assign(form, {
    name: '', emoji: '📦', desc: '', price: 0, stock: 999,
    color: '#e0f2fe', image: '', detail: '', banners: [],
  })
}

async function save() {
  if (!form.name.trim()) { error.value = '商品名称必填'; return }
  busy.value = true
  try {
    const payload = { ...form }
    if (editing.value) await api.put(`/mobile/admin/products/${editing.value}`, payload)
    else await api.post('/mobile/admin/products', payload)
    reset()
    await load()
  } catch (e) { error.value = e.message }
  busy.value = false
}

async function toggle(p) {
  try {
    await api.delete(`/mobile/admin/products/${p.id}`)
    await load()
  } catch (e) { error.value = e.message }
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-head">
      <h3>商品管理</h3>
      <span class="muted" style="font-size: 13px">这里上架的商品会立即出现在用户端商城</span>
    </div>

    <div class="panel">
      <div class="page-head">
        <h3>{{ editing ? '编辑商品' : '新增商品' }}</h3>
        <button v-if="editing" class="link" @click="reset">取消编辑</button>
      </div>
      <div class="row">
        <input v-model="form.name" placeholder="商品名称" style="width: 180px" />
        <input v-model="form.emoji" placeholder="图标" style="width: 70px" />
        <input v-model.number="form.price" type="number" min="0" step="0.1" placeholder="价格" style="width: 100px" />
        <input v-model.number="form.stock" type="number" min="0" placeholder="库存" style="width: 90px" />
        <input v-model="form.color" type="color" style="width: 50px; height: 34px" />
        <input v-model="form.desc" placeholder="一句话简介" style="width: 220px" />
      </div>
      <div class="row" style="margin-top: 10px">
        <label class="up-btn">主图<input type="file" accept="image/*" @change="onFile($event, 'image')" hidden /></label>
        <label class="up-btn">添加轮播图<input type="file" accept="image/*" multiple @change="onFile($event, 'banners')" hidden /></label>
        <span class="muted" v-if="busy">上传中…</span>
      </div>
      <div v-if="form.image" class="preview"><img :src="form.image" /></div>
      <div v-if="form.banners.length" class="banner-row">
        <div v-for="(u, i) in form.banners" :key="i" class="preview">
          <img :src="u" /><button class="link" @click="removeBanner(i)">移除</button>
        </div>
      </div>
      <textarea v-model="form.detail" rows="3" placeholder="商品详细介绍（支持换行分段）" style="width: 100%; margin-top: 10px"></textarea>
      <p v-if="error" class="err" style="margin: 10px 0 0">{{ error }}</p>
      <button class="primary" style="margin-top: 10px" :disabled="busy" @click="save">{{ editing ? '保存修改' : '添加商品' }}</button>
    </div>

    <div class="card-grid">
      <div v-for="p in items" :key="p.id" class="card-item">
        <div style="display: flex; align-items: center; gap: 12px">
          <img v-if="p.image" :src="p.image" class="thumb" />
          <span v-else class="avatar">{{ p.emoji || '商' }}</span>
          <div style="min-width: 0">
            <div class="card-title" style="margin-bottom: 2px">{{ p.name }}</div>
            <div class="card-sub">¥{{ p.price }} · 库存 {{ p.stock }} · 轮播图 {{ p.banners?.length || 0 }} 张</div>
          </div>
          <span class="badge" :class="p.active === 0 ? 'neutral' : 'transit'" style="margin-left: auto">
            {{ p.active === 0 ? '已下架' : '已上架' }}
          </span>
        </div>
        <div class="acts">
          <button class="link" @click="edit(p)">编辑</button>
          <button v-if="p.active !== 0" class="link danger" @click="toggle(p)">下架</button>
        </div>
      </div>
    </div>
    <div v-if="!items.length" class="empty">暂无商品，先在上方添加一个吧</div>
  </div>
</template>

<style scoped>
.up-btn {
  display: inline-block; padding: 7px 14px; border: 1px solid var(--line, #d9dee6);
  border-radius: 6px; cursor: pointer; font-size: 13px;
}
.thumb { width: 46px; height: 46px; object-fit: cover; border-radius: 6px; }
.preview { display: inline-block; margin: 10px 10px 0 0; text-align: center; }
.preview img { width: 60px; height: 60px; object-fit: cover; border-radius: 6px; display: block; }
.banner-row { display: flex; flex-wrap: wrap; }
.acts { display: flex; gap: 12px; margin-top: 10px; }
.danger { color: #dc2626 !important; }
textarea { border: 1px solid var(--line, #d9dee6); border-radius: 6px; padding: 8px 10px; font-size: 13px; resize: vertical; }
</style>
