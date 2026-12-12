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
/* 外层：桌面居中浅色背景，手机铺满 */
.login-page {
  min-height: 100vh;
  min-height: 100dvh;
  background: linear-gradient(135deg, #e8eefc 0%, #dbe7ff 100%);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
}

/* 模拟手机屏幕：始终窄屏，桌面居中显示 */
.login-card {
  width: min(480px, 100%);
  height: min(880px, calc(100vh - 48px));
  height: min(880px, calc(100dvh - 48px));
  background: #fff;
  border-radius: 26px;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  box-shadow: 0 18px 50px rgba(30, 58, 138, .18);
}

/* 上半屏：宣传图 */
.showcase {
  position: relative;
  flex: 0 0 34%;
  min-height: 225px;
  background: #16264a url('/app/login.jpg') center / cover no-repeat;
  display: flex;
  align-items: flex-end;
  padding: 28px 24px 46px;
}
.showcase::before {
  content: ""; position: absolute; inset: 0;
  background: linear-gradient(180deg, rgba(11, 26, 56, .30) 0%, rgba(11, 26, 56, .58) 62%, rgba(11, 26, 56, .90) 100%);
}
.showcase-inner { position: relative; color: #fff; }
.tag {
  display: inline-block; padding: 5px 12px; border-radius: 999px;
  background: rgba(255, 255, 255, .16); border: 1px solid rgba(255, 255, 255, .35);
  font-size: 12px; letter-spacing: 1px;
}
.showcase h1 { font-size: 25px; line-height: 1.35; margin: 14px 0 8px; font-weight: 600; letter-spacing: 1px; }
.showcase p { font-size: 12px; line-height: 1.8; color: rgba(255, 255, 255, .84); }

/* 下半屏：上滑卡片式表单 */
.form-side {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  margin-top: -24px;
  padding: 40px 24px calc(28px + env(safe-area-inset-bottom));
  background: #fff;
  border-radius: 24px 24px 0 0;
  box-shadow: 0 -8px 24px rgba(15, 35, 70, .12);
}
.form-wrap { width: 100%; }
.form-wrap h2 { text-align: center; font-size: 20px; letter-spacing: 1px; color: #1f2937; }
.intro { text-align: center; font-size: 12px; color: #94a3b8; margin: 6px 0 22px; }
.field-block { margin-bottom: 16px; }
.field-label { display: block; font-size: 13px; font-weight: 600; color: #475569; margin-bottom: 6px; }
.field-input {
  height: 48px; border-radius: 10px; border: 1px solid #dbe2ec;
  padding: 0 14px; background: #fbfcfe; font-size: 16px;
}
.field-input:focus { border-color: #2563eb; box-shadow: 0 0 0 3px #eaf1ff; background: #fff; }
.code-row { display: flex; gap: 8px; }
.code-row .field-input { flex: 1; min-width: 0; }
.sms {
  width: 108px; height: 48px; border-radius: 10px;
  background: #eff6ff; border: 1px solid #dbeafe; color: #2563eb; font-size: 13px; flex-shrink: 0;
}
.sms:hover { background: #e0edff; }
.sms:disabled { opacity: .55; }
.hint { font-size: 12px; color: #059669; background: #ecfdf5; border-radius: 8px; padding: 8px 10px; margin: -4px 0 12px; }
.primary {
  width: 100%; height: 48px; border-radius: 10px;
  background: #2563eb; color: #fff; font-size: 16px; letter-spacing: 2px;
  box-shadow: 0 6px 16px rgba(37, 99, 235, .22);
}
.primary:hover { background: #1d4ed8; }
.primary:disabled { opacity: .55; }
.signup { text-align: center; font-size: 12px; color: #64748b; margin-top: 12px; }
.scan-hint { margin-top: 16px; padding: 11px 12px; background: #f1f5ff; border-radius: 9px; text-align: center; font-size: 12px; color: #64748b; line-height: 1.6; }
.divider { display: flex; align-items: center; gap: 12px; margin: 18px 0 14px; color: #94a3b8; font-size: 12px; }
.divider::before, .divider::after { content: ""; flex: 1; height: 1px; background: #e2e8f0; }
.social-row { display: flex; gap: 10px; }
.social { flex: 1; height: 42px; border-radius: 9px; font-size: 13px; color: #fff; }
.social.wechat { background: #07c160; }
.social.qq { background: #12b7f5; }
.social:disabled { opacity: .55; }

/* 真机窄屏：去掉外层留白与圆角，铺满 */
@media (max-width: 560px) {
  .login-page { padding: 0; background: #0f2347; }
  .login-card { width: 100%; height: 100vh; height: 100dvh; border-radius: 0; box-shadow: none; }
  .showcase { min-height: 260px; padding: 30px 22px 52px; }
  .form-side { padding-top: 44px; }
}
</style>
