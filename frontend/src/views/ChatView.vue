<template>
  <div class="chat-wrapper">
    <!-- Chat area -->
    <div class="chat-container">
      <div class="chat-messages" ref="messagesRef">
        <div v-if="messages.length === 0" class="welcome">
          <el-icon :size="64" color="#409eff"><DataAnalysis /></el-icon>
          <h2>智能问数系统</h2>
          <p>输入自然语言问题，查询覆冰监测数据</p>
          <div class="examples">
            <el-tag
              v-for="q in exampleQueries"
              :key="q"
              class="example-tag"
              @click="sendMessage(q)"
            >{{ q }}</el-tag>
          </div>
        </div>

        <div
          v-for="(msg, idx) in messages"
          :key="idx"
          :data-msg-idx="idx"
          class="msg-anchor"
        >
          <ChatMessage :message="msg" />
        </div>
      </div>

      <div class="chat-input">
        <el-input
          v-model="inputText"
          placeholder="请输入您的问题"
          size="large"
          :disabled="loading"
          @keyup.enter="sendMessage()"
        >
          <template #append>
            <el-button
              type="primary"
              :icon="Promotion"
              :loading="loading"
              @click="sendMessage()"
            >发送</el-button>
          </template>
        </el-input>
      </div>
    </div>

    <!-- Right sidebar: session list -->
    <div class="history-panel">
      <div class="panel-header">
        <span class="panel-title">对话历史</span>
        <el-button size="small" type="primary" @click="newConversation">
          <el-icon><Plus /></el-icon>新建对话
        </el-button>
      </div>

      <div class="panel-list">
        <div v-if="sessionList.length === 0" class="empty-hint">
          暂无对话记录
        </div>
        <div
          v-for="s in sessionList"
          :key="s.id"
          class="session-item"
          :class="{ active: s.id === sessionId }"
          @click="switchSession(s.id)"
        >
          <el-icon class="item-icon"><ChatDotRound /></el-icon>
          <div class="item-content">
            <span class="item-text">{{ s.preview }}</span>
            <span class="item-time">{{ s.updatedAt }}</span>
          </div>
        </div>
      </div>

      <div class="panel-footer">
        <div class="session-info">
          <span class="session-label">当前会话</span>
          <span class="session-id">{{ sessionId.substring(0, 8) }}...</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, nextTick, watch, onMounted, computed } from 'vue'
import { Promotion, Plus, ChatDotRound } from '@element-plus/icons-vue'
import { sendQuery, getExampleQueries } from '../api/index.js'
import ChatMessage from '../components/ChatMessage.vue'

const STORAGE_KEY_SESSIONS = 'iqs_sessions'
const STORAGE_KEY_CURRENT = 'iqs_current_session'

const inputText = ref('')
const loading = ref(false)
const messages = ref([])
const messagesRef = ref(null)
const sessionId = ref('')
const sessions = ref({}) // { [sessionId]: { messages, updatedAt, preview } }

const exampleQueries = ref([])

// Session list sorted by updatedAt desc
const sessionList = computed(() =>
  Object.entries(sessions.value)
    .map(([id, s]) => ({
      id,
      preview: s.preview || '新对话',
      updatedAt: s.updatedAt || '',
    }))
    .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
)

function _now() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

function _saveSessions() {
  localStorage.setItem(STORAGE_KEY_SESSIONS, JSON.stringify(sessions.value))
  localStorage.setItem(STORAGE_KEY_CURRENT, sessionId.value)
}

function _updateCurrentSession() {
  if (!sessionId.value) return
  const userMsg = messages.value.find(m => m.role === 'user')
  sessions.value[sessionId.value] = {
    messages: messages.value,
    updatedAt: _now(),
    preview: userMsg?.content?.substring(0, 40) || '新对话',
  }
  _saveSessions()
}

// Restore from localStorage on mount
onMounted(() => {
  try {
    sessions.value = JSON.parse(localStorage.getItem(STORAGE_KEY_SESSIONS) || '{}')
  } catch {
    sessions.value = {}
  }

  const savedId = localStorage.getItem(STORAGE_KEY_CURRENT)
  if (savedId && sessions.value[savedId]) {
    sessionId.value = savedId
    messages.value = sessions.value[savedId].messages || []
  } else {
    sessionId.value = crypto.randomUUID()
    messages.value = []
  }

  nextTick(() => scrollToBottom())

  // Fetch example queries from backend config
  getExampleQueries().then(({ data }) => {
    if (data.queries?.length) exampleQueries.value = data.queries
  }).catch(() => {})
})

// Persist on change
watch(messages, () => {
  _updateCurrentSession()
}, { deep: true })

function newConversation() {
  // Save current session first
  if (messages.value.length > 0) {
    _updateCurrentSession()
  }
  sessionId.value = crypto.randomUUID()
  messages.value = []
}

function switchSession(id) {
  if (id === sessionId.value) return
  // Save current session
  if (messages.value.length > 0) {
    _updateCurrentSession()
  }
  sessionId.value = id
  messages.value = sessions.value[id]?.messages || []
  nextTick(() => scrollToBottom())
}

async function sendMessage(text) {
  const query = text || inputText.value.trim()
  if (!query || loading.value) return

  inputText.value = ''
  messages.value.push({ role: 'user', content: query })
  loading.value = true
  scrollToBottom()

  try {
    const { data } = await sendQuery(query, sessionId.value)
    messages.value.push({
      role: 'assistant',
      content: data.summary || '查询完成',
      sql: data.generated_sql,
      headers: data.table_headers,
      rows: data.query_results,
      showDetails: data.show_details,
      error: data.error,
    })
  } catch (e) {
    messages.value.push({
      role: 'assistant',
      content: '请求失败：' + (e.message || '未知错误'),
      error: e.message,
    })
  } finally {
    loading.value = false
    scrollToBottom()
  }
}

function scrollToBottom() {
  nextTick(() => {
    if (messagesRef.value) {
      messagesRef.value.scrollTop = messagesRef.value.scrollHeight
    }
  })
}
</script>

<style scoped>
.chat-wrapper {
  display: flex;
  height: 100vh;
  background: #f5f7fa;
}

.chat-container {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 24px;
}

.welcome {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: #909399;
}
.welcome h2 { margin: 16px 0 8px; color: #303133; }

.examples {
  margin-top: 24px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: center;
}
.example-tag {
  cursor: pointer;
  font-size: 14px;
}
.example-tag:hover { color: #409eff; }

.chat-input {
  padding: 16px 24px;
  background: #fff;
  border-top: 1px solid #e4e7ed;
}

/* ── Right session panel ── */
.history-panel {
  width: 280px;
  background: #fff;
  border-left: 1px solid #e4e7ed;
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
}

.panel-header {
  padding: 16px;
  border-bottom: 1px solid #ebeef5;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.panel-title {
  font-size: 15px;
  font-weight: 600;
  color: #303133;
}

.panel-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
}

.empty-hint {
  text-align: center;
  color: #c0c4cc;
  padding: 40px 0;
  font-size: 13px;
}

.session-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px;
  border-radius: 8px;
  cursor: pointer;
  transition: background 0.2s;
  margin-bottom: 4px;
}

.session-item:hover {
  background: #f0f2f5;
}

.session-item.active {
  background: #ecf5ff;
  border: 1px solid #b3d8ff;
}

.item-icon {
  color: #409eff;
  margin-top: 2px;
  flex-shrink: 0;
}

.item-content {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.item-text {
  font-size: 13px;
  color: #303133;
  line-height: 1.5;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  word-break: break-all;
}

.item-time {
  font-size: 11px;
  color: #c0c4cc;
}

.panel-footer {
  padding: 12px 16px;
  border-top: 1px solid #ebeef5;
  background: #fafafa;
}

.session-info {
  display: flex;
  align-items: center;
  gap: 8px;
}

.session-label {
  font-size: 12px;
  color: #909399;
}

.session-id {
  font-size: 12px;
  color: #606266;
  font-family: monospace;
  background: #f0f2f5;
  padding: 2px 6px;
  border-radius: 4px;
}
</style>
