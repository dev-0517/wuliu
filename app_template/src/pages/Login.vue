<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api'

const router = useRouter()
const phone = ref('')
const code = ref('')
const hint = ref('')
const sending = ref(false)
const countdown = ref(0)
let timer = null

async function sendSms() {
  hint.value = ''
  if (!/^1\d{10}$/.test(phone.value)) { hint.value = '请输入正确的 11 位手机号'; return }
  sending.value = true
  try {
    const data = await api.post('/auth/sms/send', { phone: phone.value })
    hint.value = data.demo_code
      ? `验证码：${data.demo_code}（演示环境直接回显）`
      : (data.message || '验证码已发送到你的手机，请查收短信')
    countdown.value = 60
    timer = setInterval(() => { countdown.value--; if (countdown.value <= 0) clearInterval(timer) }, 1000)
  } catch (e) { hint.value = e.message } finally { sending.value = false }
}

async function login() {
  hint.value = ''
  if (!/^1\d{10}$/.test(phone.value)) { hint.value = '请输入正确的 11 位手机号'; return }
  if (!/^\d{6}$/.test(code.value)) { hint.value = '请输入 6 位验证码'; return }
  try {
    const data = await api.post('/auth/phone-login', { phone: phone.value, code: code.value })
    saveAndGo(data)
  } catch (e) { hint.value = e.message }
}

function saveAndGo(data) {
  localStorage.setItem('app_token', data.token)
  localStorage.setItem('app_user', JSON.stringify(data.user))
  router.replace('/')
}

// ---------- 扫码登录（演示模式） ----------
const qrModal = ref(false)
const qrType = ref('wechat')
const qrStatus = ref('loading')
const qrId = ref('')
let pollTimer = null

function mulberry32(seed) {
  return function () {
    seed |= 0; seed = (seed + 0x6D2B79F5) | 0
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function drawQr(canvasEl, seed) {
  const N = 25, cell = 7
  canvasEl.width = canvasEl.height = N * cell
  const ctx = canvasEl.getContext('2d')
  ctx.fillStyle = '#fff'
  ctx.fillRect(0, 0, canvasEl.width, canvasEl.height)
  const rand = mulberry32(seed)
  const inFinder = (r, c) => (r < 7 && c < 7) || (r < 7 && c >= N - 7) || (r >= N - 7 && c < 7)
  ctx.fillStyle = qrType.value === 'wechat' ? '#07c160' : '#12b7f5'
  for (let r = 0; r < N; r++) for (let c = 0; c < N; c++) {
    if (!inFinder(r, c) && rand() < 0.45) ctx.fillRect(c * cell, r * cell, cell - 1, cell - 1)
  }
  const finder = (ox, oy) => {
    ctx.fillStyle = '#111'
    ctx.fillRect(ox * cell, oy * cell, 7 * cell, 7 * cell)
    ctx.fillStyle = '#fff'
    ctx.fillRect((ox + 1) * cell, (oy + 1) * cell, 5 * cell, 5 * cell)
    ctx.fillStyle = '#111'
    ctx.fillRect((ox + 2) * cell, (oy + 2) * cell, 3 * cell, 3 * cell)
  }
  finder(0, 0); finder(0, N - 7); finder(N - 7, 0)
}

async function openQr(type) {
  qrType.value = type
  qrStatus.value = 'loading'
  qrModal.value = true
  try {
    const data = await api.post('/auth/qr/create', {})
    qrId.value = data.uuid
    qrStatus.value = 'waiting'
    drawQr(document.getElementById('qr-canvas'), parseInt(data.uuid.slice(0, 8), 16))
    clearInterval(pollTimer)
    pollTimer = setInterval(async () => {
      if (qrStatus.value !== 'waiting') return
      try {
        const s = await api.get(`/auth/qr/poll?uuid=${data.uuid}`)
        if (s.status === 'confirmed') {
          qrStatus.value = 'confirmed'
          clearInterval(pollTimer)
          saveAndGo(s)
          setTimeout(() => qrModal.value = false, 400)
        } else if (s.status === 'expired') {
          qrStatus.value = 'expired'
          clearInterval(pollTimer)
        }
      } catch { /* 下轮重试 */ }
    }, 2000)
  } catch { qrStatus.value = 'expired' }
}

async function mockScan() {
  if (qrStatus.value !== 'waiting') return
  try {
    const data = await api.post(`/auth/qr/confirm?uuid=${qrId.value}`, {})
    qrStatus.value = 'confirmed'
    clearInterval(pollTimer)
    saveAndGo(data)
    setTimeout(() => qrModal.value = false, 400)
  } catch { qrStatus.value = 'expired' }
}
</script>

<template>
  <div class="login-page">
    <div class="login-card">
      <section class="showcase">
        <div class="showcase-inner">
          <span class="tag">智运到家 · 一站式物流服务</span>
          <h1>有快递，有梦想<br />有奔赴的方向</h1>
          <p>查快递 · 寄快递 · 一键商城购物<br />让每一程运输都清晰可见</p>
        </div>
      </section>

      <section class="form-side">
        <div class="form-wrap">
          <h2>登录界面</h2>
          <p class="intro">手机号快捷登录，未注册自动创建账号</p>

          <div class="field-block">
            <label class="field-label" for="phone">手机号</label>
            <input id="phone" v-model="phone" class="field-input" placeholder="请输入您的手机号" maxlength="11" inputmode="numeric" />
          </div>

          <div class="field-block">
            <label class="field-label" for="code">验证码</label>
            <div class="code-row">
              <input id="code" v-model="code" class="field-input" placeholder="请输入 6 位验证码" maxlength="6" inputmode="numeric" />
              <button class="sms" :disabled="countdown > 0 || sending" @click="sendSms">
                {{ countdown > 0 ? countdown + 's' : '获取验证码' }}
              </button>
            </div>
          </div>

          <p v-if="hint" class="hint">{{ hint }}</p>
          <button class="primary" @click="login">登录 / 自动注册</button>
          <p class="signup">没有账号？直接输入手机号即可注册</p>

          <div class="divider"><span>其他方式登录</span></div>
          <div class="oauth">
            <span class="ico wechat" @click="openQr('wechat')">微信</span>
            <span class="ico qq" @click="openQr('qq')">QQ</span>
          </div>
        </div>
      </section>
    </div>

    <div v-if="qrModal" class="mask" @click.self="qrModal = false; clearInterval(pollTimer)">
      <div class="qr-card">
        <h3>{{ qrType === 'wechat' ? '微信扫码登录' : 'QQ 扫码登录' }}</h3>
        <canvas id="qr-canvas" v-show="qrStatus === 'waiting'"></canvas>
        <div v-if="qrStatus === 'loading'" class="st">生成中…</div>
        <div v-if="qrStatus === 'confirmed'" class="st ok">✓ 登录成功</div>
        <div v-if="qrStatus === 'expired'" class="st">二维码已过期</div>
        <p class="demo">演示环境：点击下方按钮模拟手机扫码</p>
        <button class="primary" :disabled="qrStatus !== 'waiting'" @click="mockScan">模拟扫码登录</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  background: linear-gradient(135deg, #e8eefc 0%, #dbe7ff 100%);
  display: flex; align-items: center; justify-content: center;
  padding: 24px;
}
.login-card {
  width: min(960px, 100%);
  min-height: 540px;
  background: #fff;
  border-radius: 20px;
  overflow: hidden;
  display: flex;
  box-shadow: 0 18px 50px rgba(30, 58, 138, .14);
}

/* 左侧宣传图：深蓝蒙版，文字压在图上 */
.showcase {
  position: relative;
  flex: 1 1 50%;
  min-height: 540px;
  background: #16264a url('/app/login.jpg') center / cover no-repeat;
  display: flex; align-items: flex-end;
  padding: 40px;
}
.showcase::before {
  content: ""; position: absolute; inset: 0;
  background: linear-gradient(160deg, rgba(21, 45, 96, .10) 0%, rgba(15, 30, 66, .72) 60%, rgba(12, 24, 54, .88) 100%);
}
.showcase-inner { position: relative; color: #fff; }
.tag {
  display: inline-block; padding: 5px 12px; border-radius: 999px;
  background: rgba(255, 255, 255, .16); border: 1px solid rgba(255, 255, 255, .35);
  font-size: 12px; letter-spacing: 1px;
}
.showcase h1 { font-size: 32px; line-height: 1.35; margin: 18px 0 12px; font-weight: 600; letter-spacing: 1px; }
.showcase p { font-size: 13px; line-height: 1.9; color: rgba(255, 255, 255, .82); }

/* 右侧表单 */
.form-side { flex: 1 1 50%; display: flex; align-items: center; justify-content: center; padding: 40px 56px; }
.form-wrap { width: 100%; max-width: 340px; }
.form-wrap h2 { text-align: center; font-size: 24px; letter-spacing: 2px; color: #1f2937; }
.intro { text-align: center; font-size: 12px; color: #94a3b8; margin: 8px 0 30px; }
.field-block { margin-bottom: 18px; }
.field-label { display: block; font-size: 13px; font-weight: 600; color: #475569; margin-bottom: 8px; }
.field-input {
  height: 44px; border-radius: 8px; border: 1px solid #dbe2ec;
  padding: 0 14px; background: #fbfcfe; font-size: 14px;
}
.field-input:focus { border-color: #2563eb; box-shadow: 0 0 0 3px #eaf1ff; background: #fff; }
.code-row { display: flex; gap: 10px; }
.code-row .field-input { flex: 1; min-width: 0; }
.sms {
  width: 112px; height: 44px; border-radius: 8px;
  background: #eff6ff; border: 1px solid #dbeafe; color: #2563eb; font-size: 13px; flex-shrink: 0;
}
.sms:hover { background: #e0edff; }
.sms:disabled { opacity: .55; }
.hint { font-size: 12px; color: #059669; background: #ecfdf5; border-radius: 8px; padding: 8px 10px; margin: -4px 0 12px; }
.primary {
  width: 100%; height: 46px; border-radius: 8px;
  background: #2563eb; color: #fff; font-size: 15px; letter-spacing: 2px;
  box-shadow: 0 6px 16px rgba(37, 99, 235, .22);
}
.primary:hover { background: #1d4ed8; }
.primary:disabled { opacity: .55; }
.signup { text-align: center; font-size: 12px; color: #64748b; margin-top: 14px; }
.divider {
  display: flex; align-items: center; gap: 12px;
  margin: 28px 0 20px; color: #94a3b8; font-size: 12px;
}
.divider::before, .divider::after { content: ""; flex: 1; height: 1px; background: #e5e9f0; }
.oauth { display: flex; justify-content: center; gap: 32px; }
.ico {
  width: 40px; height: 40px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  color: #fff; font-size: 13px; font-weight: 600;
}
.ico.wechat { background: #07c160; }
.ico.qq { background: #12b7f5; }

.mask { position: fixed; inset: 0; background: rgba(0,0,0,.55); display: flex; align-items: center; justify-content: center; z-index: 50; }
.qr-card { width: min(300px, 86vw); background: #fff; border-radius: 14px; padding: 20px; text-align: center; }
.qr-card h3 { font-size: 16px; margin-bottom: 14px; }
.qr-card canvas { width: 180px; height: 180px; }
.st { color: #6b7280; font-size: 13px; padding: 20px 0; }
.st.ok { color: #059669; font-weight: 600; }
.demo { font-size: 12px; color: #d97706; margin: 10px 0; }

/* ---------- 手机端：上半屏图片 + 下方上滑式表单卡片 ---------- */
@media (max-width: 760px) {
  .login-page {
    display: block;
    padding: 0;
    background: #0f2347;
    min-height: 100vh;
    min-height: 100dvh;
  }
  .login-card {
    display: block;
    width: 100%;
    min-height: 100vh;
    min-height: 100dvh;
    border-radius: 0;
    box-shadow: none;
    background: transparent;
  }
  .showcase {
    height: 38vh;
    min-height: 260px;
    padding: 28px 22px 60px;
    border-radius: 0 0 24px 24px;
  }
  .showcase::before {
    background: linear-gradient(180deg, rgba(11, 26, 56, .30) 0%, rgba(11, 26, 56, .55) 62%, rgba(11, 26, 56, .88) 100%);
  }
  .showcase h1 { font-size: 24px; margin: 12px 0 8px; }
  .showcase p { font-size: 12px; line-height: 1.7; }

  .form-side {
    display: block;
    margin-top: -32px;
    min-height: calc(100vh - 38vh + 32px);
    padding: 46px 20px calc(30px + env(safe-area-inset-bottom));
    background: #fff;
    border-radius: 24px 24px 0 0;
    box-shadow: 0 -8px 24px rgba(15, 35, 70, .12);
  }
  .form-wrap { max-width: none; }
  .form-wrap h2 { font-size: 20px; letter-spacing: 1px; }
  .intro { margin: 6px 0 22px; }
  .field-block { margin-bottom: 16px; }
  .field-label { font-size: 13px; margin-bottom: 6px; }
  .field-input { height: 48px; font-size: 16px; border-radius: 10px; }
  .code-row { gap: 8px; }
  .sms { width: 108px; height: 48px; font-size: 13px; border-radius: 10px; }
  .primary { height: 48px; border-radius: 10px; font-size: 16px; }
  .signup { margin-top: 12px; }
  .divider { margin: 22px 0 18px; }
  .ico { width: 44px; height: 44px; font-size: 14px; }
}
</style>
