<script setup>
import { onMounted, reactive, ref } from 'vue'
import api from '../api'

const tab = ref('kb')  // kb | feedback | audit
const kb = ref([])
const feedback = ref([])
const audit = ref([])
const error = ref('')

const form = reactive({ id: null, category: '业务', question: '', answer: '', keywords: '' })
function resetForm() {
  Object.assign(form, { id: null, category: '业务', question: '', answer: '', keywords: '' })
}

async function loadKb() {
  try { kb.value = await api.get('/ai/knowledge'); error.value = '' }
  catch (e) { error.value = e.message }
}
async function loadFeedback() {
  try { feedback.value = await api.get('/ai/feedback/list'); error.value = '' }
  catch (e) { error.value = e.message }
}
async function loadAudit() {
  try { audit.value = await api.get('/ai/audit'); error.value = '' }
  catch (e) { error.value = e.message }
}
function load() {
  if (tab.value === 'kb') loadKb()
  else if (tab.value === 'feedback') loadFeedback()
  else loadAudit()
}
onMounted(load)

function edit(k) {
  Object.assign(form, { id: k.id, category: k.category, question: k.question,
    answer: k.answer, keywords: k.keywords })
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

async function save() {
  if (!form.question.trim() || !form.answer.trim()) { error.value = '问题和答案不能为空'; return }
  try {
    const body = { category: form.category, question: form.question,
      answer: form.answer, keywords: form.keywords }
    if (form.id) await api.put(`/ai/knowledge/${form.id}`, body)
    else await api.post('/ai/knowledge', body)
    resetForm(); await loadKb()
  } catch (e) { error.value = e.message }
}

async function remove(k) {
  if (!confirm(`删除知识条目「${k.question}」？`)) return
  try { await api.delete(`/ai/knowledge/${k.id}`); await loadKb() }
  catch (e) { error.value = e.message }
}

async function toggle(k) {
  try { await api.patch(`/ai/knowledge/${k.id}`, null, { params: { enabled: k.enabled ? 0 : 1 } }); await loadKb() }
  catch (e) { error.value = e.message }
}

// 一键把点踩的问答补进知识库
async function adopt(f) {
  if (!f.question) { error.value = '该反馈缺少原始问题，无法采纳'; return }
  try {
    await api.post('/ai/knowledge', {
      category: '反馈优化', question: f.question, answer: f.answer, keywords: '',
    })
    await api.delete(`/ai/feedback/${f.feedback_id}`)
    await loadFeedback()
  } catch (e) { error.value = e.message }
}

function toolsText(s) {
  try { return (JSON.parse(s || '[]')).map(x => typeof x === 'string' ? x : x.name).join(', ') || '—' }
  catch { return '—' }
}
</script>

<template>
  <div class="wrap">
    <div class="tabs">
      <button :class="{ on: tab === 'kb' }" @click="tab = 'kb'; load()">知识库</button>
      <button :class="{ on: tab === 'feedback' }" @click="tab = 'feedback'; load()">反馈优化</button>
      <button :class="{ on: tab === 'audit' }" @click="tab = 'audit'; load()">审计日志</button>
    </div>

    <p v-if="error" class="err">{{ error }}</p>

    <!-- 知识库 -->
    <template v-if="tab === 'kb'">
      <div class="card form-card">
        <h3>{{ form.id ? '编辑条目' : '新增知识条目' }}</h3>
        <div class="row">
          <input v-model="form.category" placeholder="分类，如：下单流程" />
          <input v-model="form.keywords" placeholder="关键词，逗号分隔" />
        </div>
        <input v-model="form.question" placeholder="用户问题，如：怎么下单寄快递？" />
        <textarea v-model="form.answer" rows="3" placeholder="标准答案（回答业务问题时会优先依据这里）"></textarea>
        <div class="acts">
          <button class="primary" @click="save">{{ form.id ? '保存修改' : '添加' }}</button>
          <button v-if="form.id" @click="resetForm">取消</button>
        </div>
      </div>

      <div class="card">
        <h3>知识条目（{{ kb.length }}）</h3>
        <div v-for="k in kb" :key="k.id" class="item" :class="{ off: !k.enabled }">
          <div class="item-head">
            <span class="cat">{{ k.category }}</span>
            <b>{{ k.question }}</b>
            <span class="kw">{{ k.keywords }}</span>
          </div>
          <p class="ans">{{ k.answer }}</p>
          <div class="item-acts">
            <button @click="edit(k)">编辑</button>
            <button @click="toggle(k)">{{ k.enabled ? '停用' : '启用' }}</button>
            <button class="danger" @click="remove(k)">删除</button>
          </div>
        </div>
        <p v-if="!kb.length" class="empty">暂无知识条目</p>
      </div>
    </template>

    <!-- 反馈优化 -->
    <template v-else-if="tab === 'feedback'">
      <div class="card">
        <h3>待优化问答（被点踩，{{ feedback.length }}）</h3>
        <p class="tip">把优质答案一键补进知识库，AI 下次回答会更准。</p>
        <div v-for="f in feedback" :key="f.feedback_id" class="item">
          <div class="item-head"><b>用户：{{ f.user }}</b><span class="kw">{{ f.time }}</span></div>
          <p class="q">问：{{ f.question || '（未取到原始问题）' }}</p>
          <p class="ans">答：{{ f.answer }}</p>
          <div class="item-acts"><button class="primary" @click="adopt(f)">采纳进知识库</button></div>
        </div>
        <p v-if="!feedback.length" class="empty">暂无点踩反馈 👍</p>
      </div>
    </template>

    <!-- 审计日志 -->
    <template v-else>
      <div class="card">
        <h3>AI 操作审计（最近 {{ audit.length }} 条）</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>时间</th><th>用户</th><th>意图</th><th>问题</th><th>工具</th><th>模型</th><th>耗时</th></tr></thead>
            <tbody>
              <tr v-for="a in audit" :key="a.id">
                <td>{{ a.time }}</td>
                <td>{{ a.username }}</td>
                <td><span class="tag">{{ a.intent }}</span></td>
                <td class="q-cell">{{ a.question }}</td>
                <td>{{ toolsText(a.tools) }}</td>
                <td>{{ a.model }}</td>
                <td>{{ a.latency_ms }}ms</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-if="!audit.length" class="empty">暂无审计记录</p>
      </div>
    </template>
  </div>
</template>

<style scoped>
.wrap { max-width: 960px; }
.tabs { display: flex; gap: 8px; margin-bottom: 14px; }
.tabs button {
  padding: 9px 20px; border: 1px solid var(--line); border-radius: 8px;
  background: var(--panel); cursor: pointer; font-size: 14px;
}
.tabs button.on { background: var(--accent); color: #fff; border-color: var(--accent); }
.err { color: #dc2626; font-size: 13px; }
.card {
  background: var(--panel); border: 1px solid var(--line); border-radius: 12px;
  padding: 18px; margin-bottom: 14px;
}
.card h3 { margin: 0 0 14px; font-size: 15px; }
.form-card input, .form-card textarea {
  width: 100%; box-sizing: border-box; margin-bottom: 10px;
  border: 1px solid var(--line); border-radius: 8px; padding: 9px 12px;
  font-size: 14px; outline: none; background: #fff;
}
.form-card .row { display: flex; gap: 10px; }
.form-card .row input { flex: 1; }
.acts { display: flex; gap: 8px; }
.acts button, .item-acts button, .tabs button {
  padding: 8px 16px; border: 1px solid var(--line); border-radius: 8px;
  background: #fff; cursor: pointer; font-size: 13px;
}
.acts button.primary, .item-acts button.primary {
  background: var(--accent); color: #fff; border-color: var(--accent);
}
.item { border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; margin-bottom: 10px; }
.item.off { opacity: .5; }
.item-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: 14px; }
.cat { background: var(--accent-soft); color: var(--accent); padding: 2px 8px; border-radius: 6px; font-size: 12px; }
.kw { color: var(--muted); font-size: 12px; margin-left: auto; }
.ans, .q { color: var(--muted); font-size: 13px; line-height: 1.6; margin: 8px 0; }
.item-acts { display: flex; gap: 8px; }
.item-acts button { padding: 5px 12px; }
.item-acts .danger { color: #dc2626; }
.tip { color: var(--muted); font-size: 12px; margin: -6px 0 12px; }
.empty { text-align: center; color: var(--muted); padding: 24px; font-size: 13px; }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { border-bottom: 1px solid var(--line); padding: 9px 10px; text-align: left; }
th { color: var(--muted); font-weight: 600; }
.q-cell { max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tag { background: var(--accent-soft); color: var(--accent); padding: 2px 8px; border-radius: 6px; font-size: 12px; }
</style>
