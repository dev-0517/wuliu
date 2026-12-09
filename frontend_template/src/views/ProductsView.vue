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
const bigImg = ref('')       // 放大预览的图片 URL
const confirmProduct = ref(null)  // 待下架确认的商品

async function load() {
  try { items.value = await api.get('/mobile/admin/products'); error.value = '' }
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
    error.value = ''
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
  window.scrollTo({ top: 0, behavior: 'smooth' })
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
    error.value = ''
  } catch (e) { error.value = e.message }
  busy.value = false
}

async function doToggle() {
  const p = confirmProduct.value
  if (!p) return
  confirmProduct.value = null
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
      <span class="muted" style="font-size: 13px">操作员与管理员均可上架/下架；下架后用户端商城立即同步下架</span>
    </div>

    <!-- 新增/编辑表单：操作员与管理员均可操作 -->
    <div class="panel">
      <div class="page-head">
        <h3>{{ editing ? '编辑商品' : '新增商品' }}</h3>
        <button v-if="editing" class="link" @click="reset">取消编辑</button>
      </div>

      <div class="fields">
        <label class="field">
          <span class="f-label">商品名称 <b>*</b><em>商城列表和详情显示的标题</em></span>
          <input v-model="form.name" placeholder="例如：搬家纸箱 大号" />
        </label>
        <label class="field">
          <span class="f-label">小图标<em>没传主图时显示的 emoji</em></span>
          <input v-model="form.emoji" placeholder="📦" />
        </label>
        <label class="field">
          <span class="f-label">价格（元）<em>用户购买时支付的金额</em></span>
          <input v-model.number="form.price" type="number" min="0" step="0.1" />
        </label>
        <label class="field">
          <span class="f-label">库存（件）<em>可购买数量，0 表示售罄</em></span>
          <input v-model.number="form.stock" type="number" min="0" />
        </label>
        <label class="field">
          <span class="f-label">卡片底色<em>无图片时的背景色</em></span>
          <input v-model="form.color" type="color" class="color-in" />
        </label>
      </div>

      <label class="field">
        <span class="f-label">一句话简介<em>显示在商城列表标题下方的灰色小字</em></span>
        <input v-model="form.desc" placeholder="例如：加厚五层，搬家用" />
      </label>

      <!-- 主图 -->
      <div class="field">
        <span class="f-label">商品主图<em>商城列表 + 详情首图；建议正方形图片</em></span>
        <div class="up-row">
          <label class="up-btn">＋ 选择主图<input type="file" accept="image/*" @change="onFile($event, 'image')" hidden /></label>
          <span class="muted">点击图片可放大查看，确认无误再添加商品</span>
          <span class="muted" v-if="busy">上传中…</span>
        </div>
        <div v-if="form.image" class="preview" @click="bigImg = form.image" title="点击放大">
          <img :src="form.image" /><span>主图 · 点击查看大图</span>
          <button class="link danger" @click.stop="form.image = ''">移除</button>
        </div>
        <div v-else class="up-empty">未上传主图（将显示小图标）</div>
      </div>

      <!-- 轮播图 -->
      <div class="field">
        <span class="f-label">商品轮播图<em>详情页顶部的多张图片，可一次选多张，按选择顺序轮播</em></span>
        <div class="up-row">
          <label class="up-btn">＋ 添加轮播图<input type="file" accept="image/*" multiple @change="onFile($event, 'banners')" hidden /></label>
          <span class="muted">可重复添加；点图放大核对，点“移除”删掉传错的</span>
        </div>
        <div v-if="form.banners.length" class="banner-row">
          <div v-for="(u, i) in form.banners" :key="i" class="preview" @click="bigImg = u" title="点击放大">
            <img :src="u" /><span>第 {{ i + 1 }} 张 · 点击查看大图</span>
            <button class="link danger" @click.stop="removeBanner(i)">移除</button>
          </div>
        </div>
        <div v-else class="up-empty">未添加轮播图（详情将只显示主图）</div>
      </div>

      <label class="field">
        <span class="f-label">商品详细介绍<em>详情页图片下方的长文字，支持换行分段</em></span>
        <textarea v-model="form.detail" rows="3" placeholder="例如：\n材质：加厚五层瓦楞纸\n尺寸：40×30×25cm\n适合：搬家、收纳"></textarea>
      </label>

      <p v-if="error" class="err" style="margin: 10px 0 0">{{ error }}</p>
      <button class="primary" style="margin-top: 10px" :disabled="busy" @click="save">{{ editing ? '保存修改' : '添加商品' }}</button>
    </div>

    <!-- 商品列表 -->
    <div class="list-head">商品列表（共 {{ items.length }} 件，上架的会出现在用户商城）</div>
    <div class="card-grid">
      <div v-for="p in items" :key="p.id" class="card-item">
        <div style="display: flex; align-items: center; gap: 12px">
          <img v-if="p.image" :src="p.image" class="thumb" @click="bigImg = p.image" title="点击放大" />
          <span v-else class="avatar">{{ p.emoji || '商' }}</span>
          <div style="min-width: 0">
            <div class="card-title" style="margin-bottom: 2px">{{ p.name }} <span class="muted">¥{{ p.price }}</span></div>
            <div class="card-sub">{{ p.desc || '无简介' }} · 库存 {{ p.stock }} · 轮播图 {{ p.banners?.length || 0 }} 张</div>
          </div>
          <span class="badge" :class="p.active === 0 ? 'neutral' : 'transit'" style="margin-left: auto">
            {{ p.active === 0 ? '已下架' : '已上架' }}
          </span>
        </div>
        <div class="acts">
          <button class="link" @click="edit(p)">编辑</button>
          <button v-if="p.active !== 0" class="link danger" @click="confirmProduct = p">下架</button>
        </div>
      </div>
    </div>
    <div v-if="!items.length" class="empty">{{ error ? '加载失败：' + error : '暂无商品，可在上方添加一个' }}</div>

    <!-- 图片放大预览弹窗 -->
    <div v-if="bigImg" class="mask" @click="bigImg = ''">
      <div class="big-box" @click.stop>
        <div class="big-top">
          <span>图片预览（核对无误后再添加商品）</span>
          <button class="link" @click="bigImg = ''">关闭 ✕</button>
        </div>
        <img :src="bigImg" alt="商品图片预览" />
        <div class="big-url">{{ bigImg }}</div>
      </div>
    </div>

    <!-- 下架确认弹窗 -->
    <div v-if="confirmProduct" class="mask" @click="confirmProduct = null">
      <div class="confirm-box" @click.stop>
        <div class="confirm-title">确认下架商品</div>
        <p>确定下架「{{ confirmProduct.name }}」吗？<br />下架后用户端商城会立即看不到该商品。</p>
        <div class="confirm-btns">
          <button class="link" @click="confirmProduct = null">取消</button>
          <button class="primary" @click="doToggle">确认下架</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.fields { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
.field { display: block; margin-bottom: 12px; font-size: 13px; }
.f-label { display: block; font-weight: 600; margin-bottom: 5px; color: #374151; }
.f-label b { color: #dc2626; }
.f-label em { display: block; font-style: normal; font-weight: 400; font-size: 12px; color: #9ca3af; margin-top: 2px; }
.field input:not([type=color]), .field textarea {
  width: 100%; box-sizing: border-box; border: 1px solid var(--line, #d9dee6);
  border-radius: 6px; padding: 7px 10px; font-size: 13px; resize: vertical;
}
.color-in { width: 60px; height: 34px; border: 1px solid var(--line, #d9dee6); border-radius: 6px; }
.up-row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.up-btn {
  display: inline-block; padding: 7px 14px; border: 1px solid var(--line, #d9dee6);
  border-radius: 6px; cursor: pointer; font-size: 13px; background: #fff;
}
.preview {
  display: inline-flex; flex-direction: column; align-items: center; gap: 3px;
  margin: 10px 10px 0 0; padding: 6px; border: 1px solid var(--line, #d9dee6);
  border-radius: 8px; cursor: zoom-in; font-size: 11px; color: #6b7280;
}
.preview img { width: 90px; height: 90px; object-fit: contain; border-radius: 6px; background: #f3f4f6; display: block; }
.banner-row { display: flex; flex-wrap: wrap; }
.up-empty { margin-top: 8px; padding: 10px; border: 1px dashed var(--line, #d9dee6); border-radius: 6px; color: #9ca3af; font-size: 12px; }
.thumb { width: 46px; height: 46px; object-fit: cover; border-radius: 6px; cursor: zoom-in; }
.acts { display: flex; gap: 12px; margin-top: 10px; }
.danger { color: #dc2626 !important; }
.list-head { font-size: 13px; font-weight: 600; color: #374151; margin: 16px 0 8px; }
.mask { position: fixed; inset: 0; background: rgba(0,0,0,.6); display: flex; align-items: center; justify-content: center; z-index: 9999; }
.big-box { background: #fff; border-radius: 10px; padding: 16px; max-width: 90vw; max-height: 90vh; overflow: auto; }
.big-top { display: flex; justify-content: space-between; align-items: center; font-size: 13px; margin-bottom: 10px; font-weight: 600; }
.big-box img { display: block; max-width: 76vw; max-height: 68vh; object-fit: contain; border-radius: 6px; background: #f3f4f6; }
.big-url { font-size: 11px; color: #9ca3af; margin-top: 8px; word-break: break-all; max-width: 76vw; }
.confirm-box { background: #fff; border-radius: 10px; padding: 22px 26px; width: 380px; max-width: 90vw; }
.confirm-title { font-size: 16px; font-weight: 700; margin-bottom: 10px; }
.confirm-box p { font-size: 13px; color: #4b5563; line-height: 1.8; margin: 0; }
.confirm-btns { display: flex; justify-content: flex-end; gap: 12px; margin-top: 20px; }
</style>
