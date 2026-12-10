<script setup>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '../api'

const route = useRoute()
const router = useRouter()
const uuid = ref(String(route.query.uuid || ''))
const state = ref('checking')  // checking | ready | confirming | success | error
const me = ref(null)
const msg = ref('')
const scannedUser = ref(null)  // 扫码确认后电脑端登录的用户

onMounted(async () => {
  if (!uuid.value) { state.value = 'error'; msg.value = '二维码无效，请重新扫描'; return }
  if (!localStorage.getItem('app_token')) {
    // 未登录：先登录，完成后回到本页继续确认
    router.replace(`/login?redirect=${encodeURIComponent(`/scan-confirm?uuid=${uuid.value}`)}`)
    return
  }
  try {
    me.value = await api.get('/auth/me')
    state.value = 'ready'
  } catch (e) {
    state.value = 'error'
    msg.value = '登录状态已失效，请重新登录'
  }
})

async function confirm() {
  state.value = 'confirming'
  try {
    const data = await api.post(`/auth/qr/confirm?uuid=${encodeURIComponent(uuid.value)}`, {})
    scannedUser.value = data.user
    state.value = 'success'
  } catch (e) {
    state.value = 'error'
    msg.value = e.message || '确认失败'
  }
}
</script>

<template>
  <div class="page scan">
    <div class="card box">
      <div class="ico">📱</div>
      <template v-if="state === 'checking'"><p>正在校验登录状态…</p></template>
      <template v-else-if="state === 'ready'">
        <h2>扫码登录确认</h2>
        <p class="muted">你正在使用以下账号登录管理后台</p>
        <div class="who">
          <b>{{ me?.display_name || me?.username }}</b>
          <span v-if="me?.bound_phone">{{ me.bound_phone }}</span>
        </div>
        <p class="warn">请确认这是你本人的操作。确认后，电脑端将以该账号登录。</p>
        <button class="m-btn primary" @click="confirm">确认登录</button>
        <button class="m-btn ghost" @click="router.replace('/')">取消</button>
      </template>
      <template v-else-if="state === 'confirming'"><p>正在确认…</p></template>
      <template v-else-if="state === 'success'">
        <div class="ok">✓</div>
        <h2>登录成功</h2>
        <p class="muted">电脑端将以 <b>{{ scannedUser?.display_name || scannedUser?.username }}</b> 自动登录，请返回电脑查看。</p>
        <button class="m-btn" @click="router.replace('/')">返回首页</button>
      </template>
      <template v-else>
        <div class="err-ico">!</div>
        <h2>无法确认</h2>
        <p class="muted">{{ msg }}</p>
        <button class="m-btn" @click="router.replace('/login')">去登录</button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.scan { display: flex; align-items: center; justify-content: center; min-height: 70vh; }
.box { width: 100%; max-width: 380px; text-align: center; padding: 32px 24px; }
.ico { font-size: 42px; margin-bottom: 12px; }
h2 { font-size: 19px; margin: 0 0 8px; }
.muted { color: #9ca3af; font-size: 13px; line-height: 1.6; }
.who { margin: 16px 0; padding: 14px; background: #f8faff; border-radius: 12px; display: flex; flex-direction: column; gap: 4px; }
.who b { font-size: 16px; color: #2563eb; }
.who span { color: #9ca3af; font-size: 12px; }
.warn { color: #b45309; background: #fffbeb; border-radius: 8px; padding: 10px; font-size: 12px; line-height: 1.6; margin: 0 0 16px; }
.ok { width: 56px; height: 56px; border-radius: 50%; background: #059669; color: #fff; font-size: 30px; display: flex; align-items: center; justify-content: center; margin: 0 auto 16px; }
.err-ico { width: 48px; height: 48px; border-radius: 50%; background: #dc2626; color: #fff; font-size: 26px; display: flex; align-items: center; justify-content: center; margin: 0 auto 16px; }
.m-btn { width: 100%; margin-top: 8px; }
</style>
