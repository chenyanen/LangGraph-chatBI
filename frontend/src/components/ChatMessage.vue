<template>
  <div :class="['message', message.role]">
    <div class="avatar">
      <el-icon v-if="message.role === 'user'" :size="20"><User /></el-icon>
      <el-icon v-else :size="20"><DataAnalysis /></el-icon>
    </div>
    <div class="bubble">
      <div class="content">{{ message.content }}</div>

      <!-- Error -->
      <el-alert
        v-if="message.error"
        :title="message.error"
        type="error"
        show-icon
        :closable="false"
        style="margin-top: 8px"
      />

      <!-- SQL (collapsible) -->
      <el-collapse v-if="message.sql" style="margin-top: 12px">
        <el-collapse-item title="生成的 SQL">
          <pre class="sql-code"><code v-html="highlightedSql"></code></pre>
        </el-collapse-item>
      </el-collapse>

      <!-- Data table (only if no table in showDetails) -->
      <DataTable
        v-if="message.headers?.length && !hasTableInDetails"
        :headers="message.headers"
        :rows="message.rows"
      />

      <!-- Charts from show_details -->
      <template v-if="message.showDetails?.length">
        <div v-for="(detail, i) in message.showDetails" :key="i" style="margin-top: 12px">
          <ChartView :detail="detail" />
        </div>
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import hljs from 'highlight.js/lib/core'
import sql from 'highlight.js/lib/languages/sql'
import { format } from 'sql-formatter'
import DataTable from './DataTable.vue'
import ChartView from './ChartView.vue'

hljs.registerLanguage('sql', sql)

const props = defineProps({
  message: { type: Object, required: true },
})

const highlightedSql = computed(() => {
  if (!props.message.sql) return ''
  try {
    const formatted = format(props.message.sql, { language: 'mysql', indentStyle: 'standard' })
    return hljs.highlight(formatted, { language: 'sql' }).value
  } catch {
    return hljs.highlight(props.message.sql, { language: 'sql' }).value
  }
})

// Check if showDetails contains table (show_type === '1')
const hasTableInDetails = computed(() => {
  return props.message.showDetails?.some(d => d.show_type === '1') || false
})
</script>

<style>
/* highlight.js theme (global, not scoped) */
.hljs-keyword { color: #0070c0; font-weight: bold; }
.hljs-string { color: #a31515; }
.hljs-number { color: #098658; }
.hljs-built_in { color: #267f99; }
.hljs-comment { color: #008000; font-style: italic; }
.hljs-operator { color: #000; }
.hljs-function { color: #795e26; }
.hljs-params { color: #001080; }
.hljs-title { color: #795e26; }
.hljs-type { color: #267f99; }
.hljs-attr { color: #267f99; }
.hljs-variable { color: #001080; }
.hljs-punctuation { color: #000; }
</style>

<style scoped>
.message {
  display: flex;
  gap: 12px;
  margin-bottom: 20px;
  max-width: 85%;
}
.message.user {
  flex-direction: row-reverse;
  margin-left: auto;
}
.message.assistant {
  margin-right: auto;
}
.avatar {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.message.user .avatar { background: #409eff; color: #fff; }
.message.assistant .avatar { background: #67c23a; color: #fff; }
.bubble {
  padding: 12px 16px;
  border-radius: 12px;
  background: #fff;
  box-shadow: 0 1px 4px rgba(0,0,0,0.08);
  max-width: 100%;
  overflow-x: auto;
}
.message.user .bubble { background: #409eff; color: #fff; }
.content { white-space: pre-wrap; line-height: 1.6; }
.sql-code {
  font-size: 12px;
  background: #f5f7fa;
  padding: 8px;
  border-radius: 4px;
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-all;
  font-family: 'Menlo', 'Monaco', 'Consolas', 'Courier New', monospace;
  line-height: 1.5;
}
</style>
