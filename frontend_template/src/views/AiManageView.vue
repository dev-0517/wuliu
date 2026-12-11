<script setup>
import { onMounted, ref } from 'vue'
import api from '../api'

const tab = ref('chat')  // chat | audit
const conversations = ref([])
const audit = ref([])
const search = ref('')
const error = ref('')

// 对话监控：左侧会话列表 + 右侧完整问答
const selected = ref(null)
const detail = ref(null)
const loadingDetail = ref(false)

async function loadConversations() {
  try {
    conversations.value = await api.get('/ai/conversations', { params: { q: search.value } })
    error.value = ''
  } catch (e) { error.value = e.message }
}
async function loadAudit() {
  try { audit.value = await api.get('/ai/audit'); error.value = '' }
  catch (e) { error.value = e.message }
}
function load() {
  if (tab.value === 'chat') loadConversations()
  else loadAudit()
}
onMounted(load)

async function openConversation(s) {
  selected.value = s
  loadingDetail.value = true
  detail.value = null
  try { detail.value = await api.get(`/ai/conversations/${s.session_id}`) }
  catch (e) { error.value = e.message }
  loadingDetail.value = false
}

function renderText(s) {
  return (s || '').replace(/\n/g, '<br>')
}
function toolsText(s) {
  try { return (JSON.parse(s || '[]')).map(x => typeof x === 'string' ? x : x.name).join(', ') || '—' }
  catch { return '—' }
}
</script>

<template>
  <div class="wrap">
    <div class="head">
      <div class="tabs">
        <button :class="{ on: tab === 'chat' }" @click="tab = 'chat'; load()">全部对话</button>
        <button :class="{ on: tab === 'audit' }" @click="tab = 'audit'; load()">审计日志</button>
      </div>
      <input v-if="tab === 'chat'" v-model="search" class="search" placeholder="搜索用户 / 昵称 / 手机号"
             @keyup.enter="loadConversations" />
    </div>

    <p v-if="error" class="err">{{ error }}</p>

    <!-- 全部对话：客服监控 -->
    <template v-if="tab === 'chat'">
      <div class="monitor">
        <div class="conv-list">
          <h3>用户会话（{{ conversations.length }}）</h3>
          <div v-for="s in conversations" :key="s.session_id" class="conv"
               :class="{ active: selected?.session_id === s.session_id }" @click="openConversation(s)">
            <div class="conv-top">
              <b>{{ s.display_name }}</b>
              <span class="time">{{ s.last_time }}</span>
            </div>
            <div class="conv-title">{{ s.title }}</div>
            <div class="conv-preview">{{ s.preview || '（暂无消息）' }}</div>
            <div class="conv-meta">{{ s.username }} · {{ s.message_count }} 条消息</div>
          </div>
          <p v-if="!conversations.length" class="empty">暂无对话记录</p>
        </div>

        <div class="conv-detail">
          <template v-if="detail">
            <div class="detail-head">
              <b>{{ detail.display_name }}</b>
              <span>@{{ detail.username }}</span>
            </div>
            <div class="msgs">
              <div v-for="m in detail.messages" :key="m.id" class="msg" :class="m.role">
                <div class="bubble">
                  <span class="role">{{ m.role === 'user' ? '用户' : 'AI' }}</span>
                  <div v-html="renderText(m.content)"></div>
                </div>
                <span class="time">{{ m.time }}</span>
              </div>
              <p v-if="!detail.messages.length" class="empty">该会话暂无消息</p>
            </div>
          </template>
          <div v-else class="detail-placeholder">
            {{ loadingDetail ? '加载中…' : '点击左侧会话，查看用户与 AI 的完整对话' }}
          </div>
        </div>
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
.wrap { max-width: 1100px; }
.head { display: flex; align-items: center; gap: 14px; margin-bottom: 14px; flex-wrap: wrap; }
.tabs { display: flex; gap: 8px; }
.tabs button {
  padding: 9px 20px; border: 1px solid var(--line); border-radius: 8px;
  background: var(--panel); cursor: pointer; font-size: 14px;
}
.tabs button.on { background: var(--accent); color: #fff; border-color: var(--accent); }
.search {
  flex: 1; min-width: 200px; max-width: 320px; height: 38px;
  border: 1px solid var(--line); border-radius: 8px; padding: 0 12px;
  font-size: 13px; outline: none; background: var(--panel);
}
.err { color: #dc2626; font-size: 13px; }

.monitor { display: flex; gap: 14px; align-items: flex-start; }
.conv-list {
  width: 320px; flex-shrink: 0; background: var(--panel); border: 1px solid var(--line);
  border-radius: 12px; padding: 14px; max-height: calc(100vh - 220px); overflow-y: auto;
}
.conv-list h3 { margin: 0 0 12px; font-size: 14px; }
.conv {
  border: 1px solid var(--line); border-radius: 10px; padding: 10px 12px;
  margin-bottom: 8px; cursor: pointer; transition: all .15s;
}
.conv:hover { border-color: var(--accent); }
.conv.active { border-color: var(--accent); background: var(--accent-tint); }
.conv-top { display: flex; justify-content: space-between; align-items: center; font-size: 13px; }
.conv-title { font-size: 13px; color: var(--accent); margin: 4px 0; }
.conv-preview { font-size: 12px; color: var(--muted); overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap; }
.conv-meta { font-size: 11px; color: var(--muted); margin-top: 5px; }
.time { font-size: 11px; color: var(--muted); flex-shrink: 0; }

.conv-detail {
  flex: 1; min-width: 0; background: var(--panel); border: 1px solid var(--line);
  border-radius: 12px; padding: 16px; max-height: calc(100vh - 220px);
  display: flex; flex-direction: column;
}
.detail-head { display: flex; gap: 10px; align-items: center; padding-bottom: 12px;
  border-bottom: 1px solid var(--line); font-size: 14px; }
.detail-head span { color: var(--muted); font-size: 12px; }
.msgs { flex: 1; overflow-y: auto; padding: 12px 0; }
.msg { display: flex; align-items: flex-start; gap: 10px; margin-bottom: 14px; }
.msg.user { flex-direction: row-reverse; }
.bubble {
  max-width: 78%; padding: 9px 13px; border-radius: 10px; font-size: 13px;
  line-height: 1.7; word-break: break-word; background: #f4f5fa; border: 1px solid var(--line);
}
.msg.user .bubble { background: var(--accent-soft); }
.role { display: block; font-size: 11px; color: var(--accent); font-weight: 600; margin-bottom: 3px; }
.detail-placeholder { color: var(--muted); text-align: center; padding: 60px 20px; font-size: 13px; }

.card { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; padding: 18px; }
.card h3 { margin: 0 0 14px; font-size: 15px; }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { border-bottom: 1px solid var(--line); padding: 9px 10px; text-align: left; }
th { color: var(--muted); font-weight: 600; }
.q-cell { max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tag { background: var(--accent-soft); color: var(--accent); padding: 2px 8px; border-radius: 6px; font-size: 12px; }
.empty { text-align: center; color: var(--muted); padding: 24px; font-size: 13px; }
</style>
