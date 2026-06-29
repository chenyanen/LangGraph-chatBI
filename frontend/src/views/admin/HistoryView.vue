<template>
  <div class="admin-page">
    <h2>查询历史</h2>
    <div class="toolbar">
      <el-input v-model="searchQuery" placeholder="搜索问题..." clearable style="width:300px" @keyup.enter="loadHistory" />
      <el-button type="primary" @click="loadHistory">搜索</el-button>
    </div>

    <el-table :data="historyList" border stripe v-loading="loading">
      <el-table-column type="index" label="#" width="50" />
      <el-table-column prop="created_at" label="查询时间" width="180" />
      <el-table-column label="会话ID" width="220" show-overflow-tooltip>
        <template #default="{ row }">
          <span class="session-id">{{ row.session_id }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="query" label="用户问题" width="300" show-overflow-tooltip />
      <el-table-column label="SQL 预览">
        <template #default="{ row }">
          <span class="preview">{{ row.generated_sql?.substring(0, 100) }}...</span>
        </template>
      </el-table-column>
      <el-table-column prop="status" label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="row.status === 'success' ? 'success' : 'danger'" size="small">
            {{ row.status === 'success' ? '成功' : '失败' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="duration" label="耗时(ms)" width="100" />
      <el-table-column label="操作" width="100" fixed="right">
        <template #default="{ row }">
          <el-button size="small" @click="showDetail(row)">详情</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-pagination
      v-if="total > pageSize"
      style="margin-top: 16px; justify-content: center;"
      layout="total, prev, pager, next"
      :total="total"
      :page-size="pageSize"
      v-model:current-page="currentPage"
      @current-change="loadHistory"
    />

    <!-- Detail dialog -->
    <el-dialog v-model="detailVisible" title="查询详情" width="800px">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="会话ID">{{ detail.session_id }}</el-descriptions-item>
        <el-descriptions-item label="用户问题">{{ detail.query }}</el-descriptions-item>
        <el-descriptions-item label="改写问题">{{ detail.rewritten_query }}</el-descriptions-item>
        <el-descriptions-item label="查询时间">{{ detail.created_at }}</el-descriptions-item>
        <el-descriptions-item label="耗时">{{ detail.duration }}ms</el-descriptions-item>
      </el-descriptions>
      <h4 style="margin: 16px 0 8px;">生成的 SQL</h4>
      <pre class="sql-block">{{ detail.generated_sql }}</pre>
      <h4 style="margin: 16px 0 8px;">摘要</h4>
      <p>{{ detail.summary }}</p>
      <h4 v-if="detail.error" style="margin: 16px 0 8px; color: #f56c6c;">错误信息</h4>
      <pre v-if="detail.error" class="error-block">{{ detail.error }}</pre>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { history } from '../../api/index.js'

const historyList = ref([])
const loading = ref(false)
const searchQuery = ref('')
const currentPage = ref(1)
const pageSize = 20
const total = ref(0)

const detailVisible = ref(false)
const detail = ref({})

onMounted(() => { loadHistory() })

async function loadHistory() {
  loading.value = true
  try {
    const { data } = await history.list({
      page: currentPage.value,
      page_size: pageSize,
      query: searchQuery.value || undefined,
    })
    historyList.value = data.items || []
    total.value = data.total || 0
  } catch (e) {
    ElMessage.error('加载历史失败')
  } finally {
    loading.value = false
  }
}

function showDetail(row) {
  detail.value = row
  detailVisible.value = true
}
</script>

<style scoped>
.admin-page { padding: 24px; height: 100vh; overflow-y: auto; }
.admin-page h2 { margin-bottom: 20px; color: #303133; }
.toolbar { display: flex; gap: 12px; margin-bottom: 16px; }
.preview { font-size: 12px; color: #909399; font-family: monospace; }
.session-id { font-size: 12px; color: #909399; font-family: monospace; }
.sql-block, .error-block {
  background: #f5f7fa;
  padding: 12px;
  border-radius: 4px;
  font-size: 13px;
  font-family: monospace;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 300px;
  overflow-y: auto;
}
.error-block { color: #f56c6c; background: #fef0f0; }
</style>
