<script setup>
import { onMounted, reactive, ref, computed } from 'vue'
import api from '../api'

const items = ref([])
const error = ref('')
const toast = ref('')
const keyword = ref('')
const loading = ref(false)
const accountType = ref('app')  // app=APP用户 / staff=后台账号

const form = reactive({
  username: '', password: '', display_name: '', bound_phone: '', role: 'operator', active: 1,
})
const detail = ref(null)
const editing = ref(false)
const editForm = reactive({
  display_name: '', bound_phone: '', bound_wechat: '', bound_qq: '',
  role: 'operator', account_type: 'app', active: 1,
})
const resetFor = ref(false)
const resetPwd = ref('')

const user = computed(() => {
  try { return JSON.parse(localStorage.getItem('user') || 'null') } catch { return null }
})
const isAdmin = computed(() => user.value?.role === 'admin')

const filtered = computed(() => {
  const k = keyword.value.trim().toLowerCase()
  if (!k) return items.value
  return items.value.filter(u =>
    [u.username, u.display_name, u.bound_phone].some(v => (v || '').toLowerCase().includes(k))
  )
})
const adminCount = computed(() => items.value.filter(u => u.role === 'admin' && u.active !== 0).length)

function msg(t) { toast.value = t; setTimeout(() => toast.value = '', 2200) }

async function load() {
  loading.value = true
  error.value = ''
  try {
    items.value = await api.get(`/auth/admin/users?account_type=${accountType.value}`)
  } catch (e) { error.value = e.message }
  finally { loading.value = false }
}

function switchType(t) {
  if (accountType.value === t) return
  accountType.value = t
  keyword.value = ''
  detail.value = null
  load()
}

function openDetail(u) {
  detail.value = u
  editing.value = false
  resetFor.value = false
  resetPwd.value = ''
  Object.assign(editForm, {
    display_name: u.display_name || '',
    bound_phone: u.bound_phone || '',
    bound_wechat: u.bound_wechat || '',
    bound_qq: u.bound_qq || '',
    role: u.role,
    account_type: u.account_type || 'app',
    active: u.active,
  })
}

async function add() {
  error.value = ''
  if (!form.username || !form.password) { error.value = '账号和密码必填'; return }
  try {
    await api.post('/auth/admin/users', {
      username: form.username,
      password: form.password,
      display_name: form.display_name,
      bound_phone: form.bound_phone,
      role: (accountType.value === 'staff' && isAdmin.value) ? form.role : 'operator',
      account_type: accountType.value,
      active: form.active,
    })
    Object.assign(form, {
      username: '', password: '', display_name: '', bound_phone: '', role: 'operator', active: 1,
    })
    msg(accountType.value === 'app' ? 'APP用户已创建' : '后台账号已创建')
    await load()
  } catch (e) { error.value = e.message }
}

async function saveEdit() {
  error.value = ''
  const payload = {
    display_name: editForm.display_name,
    bound_phone: editForm.bound_phone,
    bound_wechat: editForm.bound_wechat,
    bound_qq: editForm.bound_qq,
    active: editForm.active,
  }
  if (isAdmin.value) {
    payload.role = editForm.role
    payload.account_type = editForm.account_type
  }
  try {
    const r = await api.put(`/auth/admin/users/${detail.value.id}`, payload)
    Object.assign(detail.value, r)
    editing.value = false
    msg('已保存')
    await load()
  } catch (e) { error.value = e.message }
}

async function toggle(u) {
  error.value = ''
  try {
    const r = await api.put(`/auth/admin/users/${u.id}`, { active: u.active ? 0 : 1 })
    if (detail.value?.id === u.id) Object.assign(detail.value, r)
    msg(accountType.value === 'app'
      ? (u.active ? '已加入黑名单，无法登录' : '已移出黑名单，恢复使用')
      : (u.active ? '账号已停用' : '账号已恢复'))
    await load()
  } catch (e) { error.value = e.message }
}

async function doReset() {
  error.value = ''
  if (!resetPwd.value) { error.value = '新密码必填'; return }
  try {
    await api.post(`/auth/admin/users/${detail.value.id}/reset-password`, { password: resetPwd.value })
    resetFor.value = false
    resetPwd.value = ''
    msg('密码已重置')
  } catch (e) { error.value = e.message }
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-head">
      <h3>用户管理</h3>
      <span class="muted" style="font-size: 13px">
        {{ accountType === 'app'
          ? `共 ${items.length} 个APP用户 · 可加入黑名单禁止使用`
          : `共 ${items.length} 个后台账号 · 启用管理员 ${adminCount}` }}
      </span>
    </div>

    <div class="type-tabs">
      <button :class="{ on: accountType === 'app' }" @click="switchType('app')">APP 用户</button>
      <button :class="{ on: accountType === 'staff' }" @click="switchType('staff')">后台账号</button>
    </div>

    <p v-if="accountType === 'app'" class="tip">这里管理 APP 用户（扫码登录生成的访客账号 guest_… / 手机号注册账号）；管理员和操作员账号在「后台账号」中管理。</p>
    <p v-else-if="!isAdmin" class="tip" style="margin: 0 0 12px">当前为操作员账号：可新增 / 编辑 / 停用 / 黑名单 / 重置密码；修改角色、账号类型等提权操作需管理员账号。</p>

    <div class="panel">
      <div class="page-head"><h3>{{ accountType === 'app' ? '新增APP用户' : '新增后台账号' }}</h3></div>
      <div class="row">
        <input v-model="form.username" placeholder="登录账号 / 手机号" style="width: 160px" />
        <input v-model="form.password" placeholder="初始密码" style="width: 140px" />
        <input v-model="form.display_name" placeholder="昵称（选填）" style="width: 130px" />
        <input v-model="form.bound_phone" placeholder="绑定手机（选填）" style="width: 150px" />
        <select v-if="accountType === 'staff'" v-model="form.role" style="width: 120px">
          <option value="operator">操作员</option><option value="admin">管理员</option>
        </select>
        <button class="primary" @click="add">{{ accountType === 'app' ? '添加APP用户' : '添加账号' }}</button>
      </div>
      <p v-if="error" class="err" style="margin: 10px 0 0">{{ error }}</p>
    </div>

    <!-- 用户列表 -->
    <div class="panel" style="margin-top: 12px; padding: 0; overflow: hidden">
      <div class="list-toolbar"><input v-model="keyword" placeholder="搜索账号 / 昵称 / 绑定手机号" class="grow" /></div>
      <table class="user-table">
        <thead>
          <tr>
            <th>昵称</th><th>账号 / 来源</th>
            <th v-if="accountType === 'staff'">角色</th>
            <th>状态</th>
            <th v-if="accountType === 'app'">绑定手机</th>
            <th>注册时间</th><th>操作</th><th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="u in filtered" :key="u.id" @click="openDetail(u)" :class="{ disabled: !u.active }">
            <td>
              <span class="avatar sm" :style="{ background: u.role === 'admin' ? 'var(--primary)' : 'var(--ok)' }">
                {{ (u.display_name || u.username)[0] }}
              </span>
              {{ u.display_name || '未设置昵称' }}
            </td>
            <td>
              <span class="mono">{{ u.username }}</span>
              <span class="src-tag">{{ u.username.startsWith('guest_') ? '扫码访客' : (/^\d{11}$/.test(u.username) ? '手机号注册' : '') }}</span>
            </td>
            <td v-if="accountType === 'staff'">{{ u.role === 'admin' ? '管理员' : '操作员' }}</td>
            <td>
              <span class="pill" :class="u.active ? 'on' : 'off'">
                {{ u.active ? '启用' : (accountType === 'app' ? '黑名单' : '已停用') }}
              </span>
            </td>
            <td v-if="accountType === 'app'">{{ u.bound_phone || '—' }}</td>
            <td>{{ u.created_at || '—' }}</td>
            <td class="ops">
              <button class="mini" :class="u.active ? 'danger' : 'restore'" @click.stop="toggle(u)">
                {{ accountType === 'app'
                  ? (u.active ? '加入黑名单' : '恢复使用')
                  : (u.active ? '停用账号' : '恢复账号') }}
              </button>
            </td>
            <td class="arrow">›</td>
          </tr>
        </tbody>
      </table>
      <div v-if="!filtered.length && !loading" class="empty">{{ keyword ? '没有匹配的用户' : '暂无数据' }}</div>
    </div>

    <!-- 详情 -->
    <div v-if="detail" class="mask" @click.self="detail = null">
      <div class="dialog">
        <div class="dialog-head">
          <h3>{{ accountType === 'app' ? 'APP用户详情' : '后台账号详情' }}</h3>
          <button class="close" @click="detail = null">×</button>
        </div>
        <div class="dialog-body">
          <div class="detail-user">
            <span class="avatar" :style="{ background: detail.role === 'admin' ? 'var(--primary)' : 'var(--ok)' }">
              {{ (detail.display_name || detail.username)[0] }}
            </span>
            <div>
              <b>{{ detail.display_name || detail.username }}</b>
              <div class="muted">账号 {{ detail.username }} · ID {{ detail.id }}</div>
            </div>
            <span class="pill" :class="detail.active ? 'on' : 'off'">
              {{ detail.active ? '启用中' : (accountType === 'app' ? '黑名单中' : '已停用') }}
            </span>
          </div>

          <template v-if="editing">
            <div class="field"><label>昵称</label><input v-model="editForm.display_name" /></div>
            <div class="field"><label>绑定手机</label><input v-model="editForm.bound_phone" /></div>
            <div class="field"><label>绑定微信</label><input v-model="editForm.bound_wechat" /></div>
            <div class="field"><label>绑定 QQ</label><input v-model="editForm.bound_qq" /></div>
            <div v-if="isAdmin" class="field"><label>账号类型</label>
              <select v-model="editForm.account_type">
                <option value="app">APP用户</option><option value="staff">后台账号</option>
              </select>
            </div>
            <div v-if="isAdmin && editForm.account_type === 'staff'" class="field"><label>角色</label>
              <select v-model="editForm.role"><option value="operator">操作员</option><option value="admin">管理员</option></select>
            </div>
            <div class="field"><label>状态</label>
              <select v-model.number="editForm.active"><option :value="1">启用</option><option :value="0">禁用</option></select>
            </div>
            <div class="dialog-acts"><button class="primary" @click="saveEdit">保存</button><button @click="editing = false">取消</button></div>
          </template>

          <template v-else-if="resetFor">
            <div class="field"><label>新密码</label><input v-model="resetPwd" type="password" placeholder="输入新密码" /></div>
            <div class="dialog-acts"><button class="primary" @click="doReset">确认重置</button><button @click="resetFor = false">取消</button></div>
          </template>

          <template v-else>
            <div class="info-grid">
              <div><span class="k">账号</span><span>{{ detail.username }} {{ detail.username.startsWith('guest_') ? '（扫码访客）' : (/^\d{11}$/.test(detail.username) ? '（手机号注册）' : '') }}</span></div>
              <div><span class="k">账号类型</span><span>{{ detail.account_type === 'staff' ? '后台账号' : 'APP用户' }}</span></div>
              <div v-if="detail.account_type === 'staff'"><span class="k">角色</span><span>{{ detail.role === 'admin' ? '管理员' : '操作员' }}</span></div>
              <div><span class="k">注册时间</span><span>{{ detail.created_at || '—' }}</span></div>
              <div><span class="k">账号状态</span><span>{{ detail.active ? '正常使用' : (accountType === 'app' ? '已加入黑名单' : '已停用') }}</span></div>
              <div><span class="k">绑定手机</span><span>{{ detail.bound_phone || '—' }}</span></div>
              <div><span class="k">绑定微信</span><span>{{ detail.bound_wechat || '—' }}</span></div>
              <div><span class="k">绑定 QQ</span><span>{{ detail.bound_qq || '—' }}</span></div>
              <div><span class="k">用户 ID</span><span>{{ detail.id }}</span></div>
            </div>
            <div class="dialog-acts">
              <button @click="editing = true">编辑资料</button>
              <button @click="resetFor = true">重置密码</button>
              <button class="danger" @click="toggle(detail)">
                {{ accountType === 'app'
                  ? (detail.active ? '加入黑名单' : '恢复使用')
                  : (detail.active ? '停用账号' : '恢复账号') }}
              </button>
            </div>
          </template>
        </div>
      </div>
    </div>

    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.type-tabs { display: flex; gap: 8px; margin-bottom: 12px; }
.type-tabs button {
  padding: 7px 18px; border-radius: 8px; border: 1px solid var(--line);
  background: #fff; color: var(--muted); font-size: 13px;
}
.type-tabs button.on { background: var(--accent); color: #fff; border-color: var(--accent); font-weight: 600; }
.tip { margin: 0 0 12px; font-size: 13px; color: var(--info); }
.list-toolbar { padding: 12px 14px; border-bottom: 1px solid var(--line); }
.user-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.user-table th { text-align: left; padding: 9px 14px; background: var(--accent-soft); color: var(--muted); font-weight: 600; font-size: 12px; }
.user-table td { padding: 10px 14px; border-top: 1px solid var(--line); }
.user-table tbody tr { cursor: pointer; }
.user-table tbody tr:hover { background: var(--accent-tint); }
.user-table tbody tr.disabled { opacity: .6; }
.user-table td.arrow { color: var(--muted); font-size: 18px; text-align: right; }
.user-table td.ops { white-space: nowrap; }
.mini { padding: 4px 10px; font-size: 12px; border-radius: 6px; border: 1px solid var(--line); background: #fff; }
.mini.danger { color: var(--danger); border-color: #fecaca; background: #fff; }
.mini.danger:hover { background: #fef2f2; }
.mini.restore { color: var(--ok); border-color: #bbf7d0; background: #fff; }
.mini.restore:hover { background: #f0fdf4; }
.mono { font-family: ui-monospace, Menlo, Consolas, monospace; }
.src-tag { display: inline-block; margin-left: 6px; padding: 1px 6px; border-radius: 8px; font-size: 11px; background: var(--accent-soft); color: var(--muted); }
.avatar.sm { width: 26px; height: 26px; font-size: 12px; display: inline-flex; align-items: center; justify-content: center; border-radius: 50%; color: #fff; margin-right: 8px; vertical-align: middle; }
.pill { display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 11px; }
.pill.on { background: #e7f7ee; color: var(--ok); }
.pill.off { background: #fdeaea; color: var(--danger); }
.mask { position: fixed; inset: 0; background: rgba(15,23,42,.45); display: flex; align-items: center; justify-content: center; z-index: 50; }
.dialog { width: 460px; max-width: 92vw; background: #fff; border-radius: 12px; box-shadow: 0 20px 60px rgba(0,0,0,.25); overflow: hidden; }
.dialog-head { display: flex; align-items: center; justify-content: space-between; padding: 14px 18px; border-bottom: 1px solid var(--line); }
.dialog-head h3 { margin: 0; font-size: 15px; }
.close { border: none; background: none; font-size: 22px; color: var(--muted); cursor: pointer; line-height: 1; }
.dialog-body { padding: 18px; }
.detail-user { display: flex; align-items: center; gap: 12px; padding-bottom: 14px; border-bottom: 1px solid var(--line); margin-bottom: 14px; }
.detail-user .avatar { width: 44px; height: 44px; border-radius: 50%; color: #fff; display: flex; align-items: center; justify-content: center; font-size: 18px; }
.detail-user .pill { margin-left: auto; }
.info-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px 18px; }
.info-grid > div { display: flex; flex-direction: column; gap: 3px; }
.info-grid .k { font-size: 11px; color: var(--muted); }
.field { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }
.field label { width: 80px; font-size: 13px; color: var(--muted); flex-shrink: 0; }
.field input, .field select { flex: 1; }
.dialog-acts { display: flex; gap: 8px; margin-top: 16px; justify-content: flex-end; }
.toast { position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%); background: #111827; color: #fff; padding: 10px 18px; border-radius: 8px; font-size: 13px; z-index: 99; }
</style>
