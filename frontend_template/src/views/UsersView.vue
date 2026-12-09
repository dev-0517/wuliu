<script setup>
import { onMounted, reactive, ref, computed } from 'vue'
import api from '../api'

const items = ref([])
const error = ref('')
const toast = ref('')
const keyword = ref('')
const loading = ref(false)
const form = reactive({ username: '', password: '', role: 'operator', display_name: '', active: 1 })
const editing = ref(null)          // 正在编辑的 id
const editForm = reactive({ display_name: '', bound_phone: '', role: 'operator', active: 1 })
const resetFor = ref(null)         // 正在重置密码的用户
const resetPwd = ref('')

const user = computed(() => {
  try { return JSON.parse(localStorage.getItem('user') || 'null') } catch { return null }
})
const isAdmin = computed(() => user.value?.role === 'admin')
const filtered = computed(() => {
  const k = keyword.value.trim().toLowerCase()
  if (!k) return items.value
  return items.value.filter(u => [u.username, u.display_name, u.bound_phone].some(v => (v || '').toLowerCase().includes(k)))
})
const adminCount = computed(() => items.value.filter(u => u.role === 'admin' && u.active !== 0).length)

function msg(t) { toast.value = t; setTimeout(() => toast.value = '', 2000) }

async function load() {
  loading.value = true
  try { items.value = await api.get('/auth/admin/users') }
  catch (e) { error.value = e.message }
  finally { loading.value = false }
}

async function add() {
  error.value = ''
  if (!form.username || !form.password) { error.value = '账号和密码必填'; return }
  try {
    await api.post('/auth/admin/users', { ...form })
    Object.assign(form, { username: '', password: '', role: 'operator', display_name: '', active: 1 })
    msg('账号已创建'); await load()
  } catch (e) { error.value = e.message }
}

function startEdit(u) {
  editing.value = u.id
  Object.assign(editForm, { display_name: u.display_name || '', bound_phone: u.bound_phone || '', role: u.role, active: u.active })
}
async function saveEdit() {
  error.value = ''
  try {
    await api.put(`/auth/admin/users/${editing.value}`, { ...editForm })
    editing.value = null; msg('已保存'); await load()
  } catch (e) { error.value = e.message }
}

async function toggle(u) {
  error.value = ''
  try {
    await api.put(`/auth/admin/users/${u.id}`, { active: u.active ? 0 : 1 })
    msg(u.active ? '账号已停用' : '账号已启用'); await load()
  } catch (e) { error.value = e.message }
}

async function doReset() {
  error.value = ''
  if (!resetPwd.value) { error.value = '新密码必填'; return }
  try {
    await api.post(`/auth/admin/users/${resetFor.value}/reset-password`, { password: resetPwd.value })
    resetFor.value = null; resetPwd.value = ''; msg('密码已重置'); await load()
  } catch (e) { error.value = e.message }
}

onMounted(load)
</script>

<style scoped>
.toast { position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%); background: #111827; color: #fff; padding: 10px 18px; border-radius: 8px; font-size: 13px; z-index: 99; box-shadow: 0 6px 20px rgba(0,0,0,.2); }
</style>

<template>
  <div>
    <div class="page-head">
      <h3>用户管理</h3>
      <span class="muted" style="font-size: 13px">管理平台所有账号 · 共 {{ items.length }} 个用户（启用管理员 {{ adminCount }}）</span>
    </div>

    <p v-if="!isAdmin" class="err" style="margin: 0 0 12px">当前为操作员账号：可查看用户列表；新增 / 编辑 / 停用 / 重置密码需管理员账号登录。</p>

    <div v-if="isAdmin" class="panel">
      <div class="page-head"><h3>新增账号</h3></div>
      <div class="row">
        <input v-model="form.username" placeholder="登录账号" style="width: 150px" />
        <input v-model="form.password" placeholder="初始密码" style="width: 150px" />
        <input v-model="form.display_name" placeholder="昵称（选填）" style="width: 140px" />
        <select v-model="form.role" style="width: 120px">
          <option value="operator">操作员</option>
          <option value="admin">管理员</option>
        </select>
        <button class="primary" @click="add">添加账号</button>
      </div>
      <p class="muted" style="font-size: 12px; margin: 8px 0 0">账号即登录用户名；管理员拥有全部操作权限，操作员只能查看。停用后该账号将无法登录。</p>
      <p v-if="error" class="err" style="margin: 10px 0 0">{{ error }}</p>
    </div>

    <div class="panel" style="margin-top: 12px">
      <div class="row">
        <input v-model="keyword" placeholder="搜索账号 / 昵称 / 绑定手机号" class="grow" />
      </div>
    </div>

    <div class="card-grid">
      <div v-for="u in filtered" :key="u.id" class="card-item">
        <div style="display: flex; align-items: center; gap: 12px">
          <span class="avatar" :style="{ background: u.role === 'admin' ? 'var(--primary)' : 'var(--ok)' }">{{ (u.display_name || u.username)[0] }}</span>
          <div>
            <div class="card-title" style="margin-bottom: 2px">{{ u.display_name || u.username }}</div>
            <div class="card-sub">账号 {{ u.username }} · ID {{ u.id }}</div>
          </div>
        </div>
        <div class="card-row"><span class="k">角色</span><span>{{ u.role === 'admin' ? '管理员' : '操作员' }}</span></div>
        <div class="card-row"><span class="k">状态</span><span :style="{ color: u.active ? 'var(--ok)' : 'var(--danger)' }">{{ u.active ? '启用' : '已停用' }}</span></div>
        <div class="card-row"><span class="k">绑定手机</span><span>{{ u.bound_phone || '—' }}</span></div>
        <div class="card-row"><span class="k">注册时间</span><span>{{ u.created_at || '—' }}</span></div>

        <template v-if="editing === u.id">
          <div class="row" style="margin-top: 8px">
            <input v-model="editForm.display_name" placeholder="昵称" style="width: 110px" />
            <input v-model="editForm.bound_phone" placeholder="绑定手机" style="width: 130px" />
          </div>
          <div class="row" style="margin-top: 6px">
            <select v-model="editForm.role" style="width: 120px"><option value="operator">操作员</option><option value="admin">管理员</option></select>
            <select v-model.number="editForm.active" style="width: 100px"><option :value="1">启用</option><option :value="0">停用</option></select>
          </div>
          <div class="card-foot"><button class="primary" @click="saveEdit">保存</button><button @click="editing = null">取消</button></div>
        </template>
        <template v-else-if="resetFor === u.id">
          <div class="row" style="margin-top: 8px"><input v-model="resetPwd" placeholder="输入新密码" type="password" style="width: 160px" /></div>
          <div class="card-foot"><button class="primary" @click="doReset">确认重置</button><button @click="resetFor = null">取消</button></div>
        </template>
        <div v-else-if="isAdmin" class="card-foot">
          <button class="link" @click="startEdit(u)">编辑</button>
          <button class="link" @click="resetFor = u.id; resetPwd = ''">重置密码</button>
          <button class="link" :style="{ color: u.active ? 'var(--danger)' : 'var(--ok)' }" @click="toggle(u)">{{ u.active ? '停用' : '启用' }}</button>
        </div>
      </div>
    </div>
    <div v-if="!filtered.length && !loading" class="empty">{{ keyword ? '没有匹配的用户' : '暂无用户' }}</div>

    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>
