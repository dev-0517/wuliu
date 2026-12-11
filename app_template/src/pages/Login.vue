<script setup>
import { ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import api from '../api'

const router = useRouter()
const route = useRoute()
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
  const redirect = route.query.redirect
  router.replace(typeof redirect === 'string' && redirect.startsWith('/') ? redirect : '/')
}

// 微信/QQ 一键登录（演示模式：以昵称创建/匹配账号）
const socialBusy = ref('')
async function socialLogin(provider) {
  hint.value = ''
  const name = provider === 'wechat' ? '微信用户' : 'QQ用户'
  const nickname = window.prompt(`请输入${provider === 'wechat' ? '微信' : 'QQ'}昵称（演示授权登录）`, name)
  if (!nickname) return
  socialBusy.value = provider
  try {
    const data = await api.post('/auth/social-login', { provider, nickname: nickname.trim() })
    saveAndGo(data)
  } catch (e) { hint.value = e.message } finally { socialBusy.value = '' }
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
          <div class="social-row">
            <button class="social wechat" :disabled="socialBusy === 'wechat'" @click="socialLogin('wechat')">💚 微信一键登录</button>
            <button class="social qq" :disabled="socialBusy === 'qq'" @click="socialLogin('qq')">💙 QQ一键登录</button>
          </div>
          <p class="scan-hint">在电脑端管理后台选择「扫码登录」后，用本 APP 扫码即可快速登录</p>
        </div>
      </section>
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
.scan-hint { margin-top: 22px; padding: 11px 12px; background: #f1f5ff; border-radius: 9px; text-align: center; font-size: 12px; color: #64748b; line-height: 1.6; }
.divider { display: flex; align-items: center; gap: 12px; margin: 20px 0 14px; color: #94a3b8; font-size: 12px; }
.divider::before, .divider::after { content: ""; flex: 1; height: 1px; background: #e2e8f0; }
.social-row { display: flex; gap: 10px; }
.social { flex: 1; height: 42px; border-radius: 9px; font-size: 13px; color: #fff; }
.social.wechat { background: #07c160; }
.social.qq { background: #12b7f5; }
.social:disabled { opacity: .55; }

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
  .scan-hint { margin-top: 16px; }
}
</style>
