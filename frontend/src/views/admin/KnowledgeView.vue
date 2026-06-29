<template>
  <div class="admin-page">
    <div class="page-header">
      <h2>知识库管理</h2>
      <div class="header-actions">
        <el-button @click="exportGraph" :loading="exporting">
          <el-icon><Download /></el-icon>导出 Excel
        </el-button>
        <el-upload :show-file-list="false" :before-upload="beforeGraphImport" :http-request="importGraph" accept=".xlsx">
          <el-button :loading="importing">
            <el-icon><Upload /></el-icon>导入 Excel
          </el-button>
        </el-upload>
        <el-button @click="backupGraph" :loading="backingUp">
          <el-icon><FolderOpened /></el-icon>备份
        </el-button>
        <el-button @click="showRestoreDialog">
          <el-icon><Clock /></el-icon>恢复
        </el-button>
        <el-button type="success" :loading="syncing" @click="syncToNeo4j">
          <el-icon><Upload /></el-icon>同步到 Neo4j
        </el-button>
      </div>
    </div>

    <el-tabs v-model="activeTab" type="border-card">
      <!-- DDL -->
      <el-tab-pane label="DDL 表结构" name="ddl">
        <div class="toolbar">
          <el-input v-model="ddlSearch" placeholder="搜索表名..." clearable style="width:300px" />
          <el-upload :show-file-list="false" :before-upload="beforeDDLUpload" :http-request="uploadDDL" accept=".txt,.sql,.docx" multiple>
            <el-button type="primary">上传文件</el-button>
          </el-upload>
          <el-button @click="showCreateDDL">新建文件</el-button>
          <el-button type="warning" :loading="generatingAll" @click="generateAllDocs">生成全部文档</el-button>
          <el-button v-if="ddlSelected.length" type="danger" @click="batchDeleteDDL">批量删除 ({{ ddlSelected.length }})</el-button>
        </div>
        <el-table :data="filteredDDLs" border stripe @selection-change="onDDLSelectChange">
          <el-table-column type="selection" width="45" />
          <el-table-column prop="name" label="文件名" width="300" />
          <el-table-column label="大小" width="100">
            <template #default="{ row }">{{ formatSize(row.size) }}</template>
          </el-table-column>
          <el-table-column label="修改时间" width="180">
            <template #default="{ row }">{{ formatTime(row.modified) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="240" fixed="right">
            <template #default="{ row }">
              <el-button size="small" @click="editDDL(row)">编辑</el-button>
              <el-button size="small" type="warning" :loading="generatingMap[row.name]" @click="generateSingleDoc(row.name)">生成文档</el-button>
              <el-button size="small" type="danger" @click="deleteDDL(row.name)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- SQL Pairs -->
      <el-tab-pane label="SQL 模板对" name="sql">
        <div class="toolbar">
          <el-input v-model="sqlSearch" placeholder="搜索问题..." clearable style="width:300px" />
          <el-button type="primary" @click="showCreateSqlPair">新增模板对</el-button>
          <el-upload :show-file-list="false" :before-upload="beforeSqlImport" :http-request="importSqlPairs" accept=".yaml,.yml">
            <el-button>导入 YAML</el-button>
          </el-upload>
          <el-button @click="exportSqlPairs">导出 YAML</el-button>
          <el-button v-if="sqlSelected.length" type="danger" @click="batchDeleteSqlPairs">批量删除 ({{ sqlSelected.length }})</el-button>
          <el-button type="success" :loading="training" @click="startTraining">语料训练</el-button>
        </div>
        <el-table :data="filteredSqlPairs" border stripe @selection-change="onSqlSelectChange">
          <el-table-column type="selection" width="45" />
          <el-table-column type="index" label="#" width="50" />
          <el-table-column prop="question" label="用户问题" min-width="300" show-overflow-tooltip />
          <el-table-column label="SQL 模板" min-width="400">
            <template #default="{ row }">
              <el-text truncated style="font-family: monospace; font-size: 12px;">{{ row.template_sql }}</el-text>
            </template>
          </el-table-column>
          <el-table-column label="来源文件" width="140" prop="_file" show-overflow-tooltip />
          <el-table-column label="操作" width="140" fixed="right">
            <template #default="{ row }">
              <el-button size="small" @click="editSqlPair(row)">编辑</el-button>
              <el-button size="small" type="danger" @click="deleteSqlPair(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- Documents -->
      <el-tab-pane label="业务文档" name="doc">
        <div class="toolbar">
          <el-input v-model="docSearch" placeholder="搜索表名..." clearable style="width:300px" />
          <el-upload :show-file-list="false" :before-upload="beforeDocUpload" :http-request="uploadDoc" accept=".txt,.docx" multiple>
            <el-button type="primary">上传文件</el-button>
          </el-upload>
          <el-button @click="showCreateDoc">新建文件</el-button>
          <el-button v-if="docSelected.length" type="danger" @click="batchDeleteDoc">批量删除 ({{ docSelected.length }})</el-button>
        </div>
        <el-table :data="filteredDocs" border stripe @selection-change="onDocSelectChange">
          <el-table-column type="selection" width="45" />
          <el-table-column prop="name" label="文件名" width="300" />
          <el-table-column label="大小" width="100">
            <template #default="{ row }">{{ formatSize(row.size) }}</template>
          </el-table-column>
          <el-table-column label="修改时间" width="180">
            <template #default="{ row }">{{ formatTime(row.modified) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="160" fixed="right">
            <template #default="{ row }">
              <el-button size="small" @click="editDoc(row)">编辑</el-button>
              <el-button size="small" type="danger" @click="deleteDoc(row.name)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>
    </el-tabs>

    <!-- DDL Edit Dialog -->
    <el-dialog v-model="ddlDialogVisible" :title="'编辑 DDL: ' + ddlForm.name" width="800px">
      <el-input v-model="ddlForm.content" type="textarea" :rows="20" style="font-family: monospace" />
      <template #footer>
        <el-button @click="ddlDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="ddlSaving" @click="saveDDL">保存</el-button>
      </template>
    </el-dialog>

    <!-- Doc Edit Dialog -->
    <el-dialog v-model="docDialogVisible" :title="'编辑文档: ' + docForm.name" width="800px">
      <el-input v-model="docForm.content" type="textarea" :rows="20" style="font-family: monospace" />
      <template #footer>
        <el-button @click="docDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="docSaving" @click="saveDoc">保存</el-button>
      </template>
    </el-dialog>

    <!-- Create File Dialog -->
    <el-dialog v-model="createDialogVisible" :title="createType === 'ddl' ? '新建 DDL 文件' : '新建业务文档'" width="800px">
      <el-form label-width="80px">
        <el-form-item label="文件名">
          <el-input v-model="createForm.name" placeholder="输入文件名（如：table_name）" />
        </el-form-item>
        <el-form-item label="内容">
          <el-input v-model="createForm.content" type="textarea" :rows="20" style="font-family: monospace" placeholder="输入文件内容..." />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="createSaving" @click="createFile">创建</el-button>
      </template>
    </el-dialog>

    <!-- SQL Pair Edit/Create Dialog -->
    <el-dialog v-model="sqlPairDialogVisible" :title="sqlPairEditing ? '编辑 SQL 模板对' : '新增 SQL 模板对'" width="800px">
      <el-form label-width="100px">
        <el-form-item label="用户问题">
          <el-input v-model="sqlPairForm.question" placeholder="输入用户自然语言问题，如：查询今天覆冰线路条数" />
        </el-form-item>
        <el-form-item label="SQL 模板">
          <el-input v-model="sqlPairForm.template_sql" type="textarea" :rows="12" style="font-family: monospace"
            placeholder="输入 SQL 模板，实体用 {placeholder} 表示，如：SELECT ... WHERE station = '{station}'" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="sqlPairDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="sqlPairSaving" @click="saveSqlPair">保存</el-button>
      </template>
    </el-dialog>

    <!-- Sync Result Dialog -->
    <el-dialog v-model="syncResultVisible" title="同步到 Neo4j" width="500px" :close-on-click-modal="false">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="状态">
          <el-tag :type="syncProgress.status === 'completed' ? 'success' : syncProgress.status === 'failed' ? 'danger' : 'warning'">
            {{ syncProgress.status === 'completed' ? '已完成' : syncProgress.status === 'failed' ? '失败' : '同步中...' }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="进度">
          <el-progress :percentage="syncProgress.percentage" :status="syncProgress.status === 'completed' ? 'success' : ''" />
        </el-descriptions-item>
        <el-descriptions-item label="当前步骤">{{ syncProgress.stepMessage }}</el-descriptions-item>
      </el-descriptions>
      <div v-if="syncProgress.status === 'completed'" style="margin-top: 12px;">
        <el-descriptions :column="1" border size="small">
          <el-descriptions-item label="DDL 表数量">{{ syncResult.ddl_tables }}</el-descriptions-item>
          <el-descriptions-item label="文档提取表数量">{{ syncResult.doc_tables }}</el-descriptions-item>
          <el-descriptions-item label="写入节点数">{{ syncResult.nodes_written }}</el-descriptions-item>
          <el-descriptions-item label="写入关系数">{{ syncResult.rels_written }}</el-descriptions-item>
          <el-descriptions-item label="缓存已清除">{{ syncResult.cache_cleared ? '是' : '否' }}</el-descriptions-item>
        </el-descriptions>
      </div>
      <div v-if="syncProgress.message" style="margin-top: 12px;">
        <el-alert :title="syncProgress.message" :type="syncProgress.status === 'failed' ? 'error' : 'info'" show-icon />
      </div>
      <template #footer>
        <el-button type="primary" :disabled="syncing" @click="syncResultVisible = false">
          {{ syncing ? '请等待...' : '确定' }}
        </el-button>
      </template>
    </el-dialog>

    <!-- Generate Docs Result Dialog -->
    <el-dialog v-model="generateResultVisible" title="文档生成进度" width="600px" :close-on-click-modal="false">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="状态">
          <el-tag :type="generateResult.status === 'completed' ? 'success' : generateResult.status === 'failed' ? 'danger' : 'warning'">
            {{ generateResult.status === 'completed' ? '已完成' : generateResult.status === 'failed' ? '失败' : '生成中...' }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="进度">
          <el-progress :percentage="generateResult.progress || 0" :status="generateResult.status === 'completed' ? 'success' : ''" />
        </el-descriptions-item>
        <el-descriptions-item label="总计">{{ generateResult.total }} 个表</el-descriptions-item>
        <el-descriptions-item label="成功">{{ generateResult.success }} 个</el-descriptions-item>
        <el-descriptions-item label="失败">{{ generateResult.failed }} 个</el-descriptions-item>
      </el-descriptions>
      <div v-if="generateResult.results?.length" style="margin-top: 12px; max-height: 400px; overflow-y: auto;">
        <el-table :data="generateResult.results" border size="small">
          <el-table-column prop="table" label="表名" width="200" />
          <el-table-column label="状态" width="80">
            <template #default="{ row }">
              <el-tag :type="row.success ? 'success' : 'danger'">{{ row.success ? '成功' : '失败' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="message" label="消息" />
        </el-table>
      </div>
      <template #footer>
        <el-button type="primary" :disabled="generatingAll" @click="generateResultVisible = false">
          {{ generatingAll ? '请等待...' : '确定' }}
        </el-button>
      </template>
    </el-dialog>

    <!-- Training Result Dialog -->
    <el-dialog v-model="trainResultVisible" title="语料训练进度" width="500px" :close-on-click-modal="false">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="状态">
          <el-tag :type="trainProgress.status === 'completed' ? 'success' : trainProgress.status === 'failed' ? 'danger' : 'warning'">
            {{ trainProgress.status === 'completed' ? '已完成' : trainProgress.status === 'failed' ? '失败' : '训练中...' }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="进度">
          <el-progress :percentage="trainProgress.percentage || 0" :status="trainProgress.status === 'completed' ? 'success' : ''" />
        </el-descriptions-item>
        <el-descriptions-item label="当前步骤">{{ trainProgress.stepMessage || '-' }}</el-descriptions-item>
      </el-descriptions>
      <div v-if="trainResult.tables_updated > 0 || trainResult.descriptions_added > 0" style="margin-top: 12px;">
        <el-descriptions :column="1" border size="small">
          <el-descriptions-item label="更新表数">{{ trainResult.tables_updated }} 张</el-descriptions-item>
          <el-descriptions-item label="新增描述">{{ trainResult.descriptions_added }} 条</el-descriptions-item>
          <el-descriptions-item label="跳过重复">{{ trainResult.descriptions_skipped }} 条</el-descriptions-item>
        </el-descriptions>
        <div v-if="trainResult.details?.length" style="margin-top: 12px; max-height: 300px; overflow-y: auto;">
          <div v-for="d in trainResult.details" :key="d.table" style="margin-bottom: 8px;">
            <el-tag type="info" size="small">{{ d.table }}</el-tag>
            <ul style="margin: 4px 0 0 20px; padding: 0;">
              <li v-for="desc in d.descriptions" :key="desc" style="font-size: 13px; color: #606266;">{{ desc }}</li>
            </ul>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button type="primary" :disabled="training" @click="trainResultVisible = false">
          {{ training ? '请等待...' : '确定' }}
        </el-button>
      </template>
    </el-dialog>

    <!-- Restore Dialog -->
    <el-dialog v-model="restoreDialogVisible" title="从备份恢复" width="600px" :close-on-click-modal="false">
      <el-table :data="backupList" border stripe empty-text="暂无备份文件" highlight-current-row
        @current-change="(row) => { selectedBackup = row }">
        <el-table-column prop="filename" label="备份文件名" min-width="260" />
        <el-table-column label="大小" width="100">
          <template #default="{ row }">{{ formatSize(row.size) }}</template>
        </el-table-column>
        <el-table-column label="备份时间" width="180">
          <template #default="{ row }">{{ formatTime(row.modified) }}</template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button @click="restoreDialogVisible = false">取消</el-button>
        <el-button type="warning" :loading="restoring" :disabled="!selectedBackup" @click="restoreGraph">
          {{ restoring ? '恢复中...' : '恢复选中备份' }}
        </el-button>
      </template>
    </el-dialog>

    <!-- Import Result Dialog -->
    <el-dialog v-model="importResultVisible" title="导入结果" width="400px">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="表数量">{{ importResult.tables ?? 0 }}</el-descriptions-item>
        <el-descriptions-item label="字段数量">{{ importResult.columns ?? 0 }}</el-descriptions-item>
        <el-descriptions-item label="索引数量">{{ importResult.indexes ?? 0 }}</el-descriptions-item>
        <el-descriptions-item label="约束数量">{{ importResult.constraints ?? 0 }}</el-descriptions-item>
        <el-descriptions-item label="关联关系">{{ importResult.relationships ?? 0 }}</el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <el-button type="primary" @click="importResultVisible = false">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Upload, Download, FolderOpened, Clock } from '@element-plus/icons-vue'
import { knowledge, sqlPairs as sqlPairsApi } from '../../api/index.js'

const activeTab = ref('ddl')
const syncing = ref(false)
const generatingAll = ref(false)
const generatingMap = ref({})

// DDL
const ddls = ref([])
const ddlSearch = ref('')
const ddlSelected = ref([])
const ddlDialogVisible = ref(false)
const ddlSaving = ref(false)
const ddlForm = ref({ name: '', content: '' })
const filteredDDLs = computed(() =>
  ddls.value.filter(d => !ddlSearch.value || d.name.includes(ddlSearch.value))
)

// Create file dialog
const createDialogVisible = ref(false)
const createSaving = ref(false)
const createType = ref('ddl') // 'ddl' or 'doc'
const createForm = ref({ name: '', content: '' })

// SQL Pairs
const sqlPairsList = ref([])
const sqlSearch = ref('')
const sqlSelected = ref([])
const sqlPairDialogVisible = ref(false)
const sqlPairSaving = ref(false)
const sqlPairEditing = ref(false)
const sqlPairForm = ref({ question: '', template_sql: '', _file: '', _index: -1 })
const filteredSqlPairs = computed(() =>
  sqlPairsList.value.filter(p => !sqlSearch.value || p.question.includes(sqlSearch.value))
)

// Docs
const docs = ref([])
const docSearch = ref('')
const docSelected = ref([])
const docDialogVisible = ref(false)
const docSaving = ref(false)
const docForm = ref({ name: '', content: '' })
const filteredDocs = computed(() =>
  docs.value.filter(d => !docSearch.value || d.name.includes(docSearch.value))
)

// Sync result
const syncResultVisible = ref(false)
const syncResult = ref({ ddl_tables: 0, doc_tables: 0, nodes_written: 0, rels_written: 0, neo4j_cleared: false, cache_cleared: false, errors: [] })
const syncProgress = ref({ status: '', percentage: 0, stepMessage: '', message: '' })
let syncPollTimer = null

// Generate docs result
const generateResultVisible = ref(false)
const generateResult = ref({ total: 0, success: 0, failed: 0, results: [], status: '', message: '', progress: 0 })

// Training
const training = ref(false)
const trainResultVisible = ref(false)
const trainProgress = ref({ status: '', percentage: 0, stepMessage: '', message: '' })
const trainResult = ref({ tables_updated: 0, descriptions_added: 0, descriptions_skipped: 0 })
let trainPollTimer = null

// Graph export / import / backup / restore
const exporting = ref(false)
const importing = ref(false)
const backingUp = ref(false)
const restoring = ref(false)
const restoreDialogVisible = ref(false)
const backupList = ref([])
const selectedBackup = ref(null)
const importResultVisible = ref(false)
const importResult = ref({})

onMounted(() => { loadAll() })

async function loadAll() {
  try {
    const [ddlRes, docRes, sqlRes] = await Promise.all([
      knowledge.getDDL(),
      knowledge.getDocs(),
      sqlPairsApi.list(),
    ])
    ddls.value = ddlRes.data || []
    docs.value = docRes.data || []
    sqlPairsList.value = sqlRes.data || []
  } catch (e) {
    ElMessage.error('加载数据失败: ' + e.message)
  }
}

function formatSize(bytes) {
  if (!bytes) return '-'
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / 1024 / 1024).toFixed(1) + ' MB'
}

function formatTime(ts) {
  if (!ts) return '-'
  const d = new Date(ts * 1000)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

// ─── Create File ─────────────────────────────────────────────────────────

function showCreateDDL() {
  createType.value = 'ddl'
  createForm.value = { name: '', content: '' }
  createDialogVisible.value = true
}

function showCreateDoc() {
  createType.value = 'doc'
  createForm.value = { name: '', content: '' }
  createDialogVisible.value = true
}

async function createFile() {
  if (!createForm.value.name.trim()) {
    ElMessage.warning('请输入文件名')
    return
  }
  createSaving.value = true
  try {
    if (createType.value === 'ddl') {
      await knowledge.createDDL(createForm.value.name.trim(), createForm.value.content)
    } else {
      await knowledge.createDoc(createForm.value.name.trim(), createForm.value.content)
    }
    ElMessage.success('创建成功')
    createDialogVisible.value = false
    loadAll()
  } catch (e) {
    ElMessage.error('创建失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    createSaving.value = false
  }
}

// ─── DDL ────────────────────────────────────────────────────────────────

function beforeDDLUpload(file) {
  const ok = file.name.endsWith('.txt') || file.name.endsWith('.sql') || file.name.endsWith('.docx')
  if (!ok) ElMessage.error('只支持 .txt / .sql / .docx 文件')
  return ok
}

async function uploadDDL(option) {
  try {
    await knowledge.uploadDDL(option.file)
    ElMessage.success('上传成功')
    loadAll()
  } catch (e) {
    ElMessage.error('上传失败: ' + (e.response?.data?.detail || e.message))
  }
}

async function editDDL(row) {
  try {
    const { data } = await knowledge.getDDLFile(row.name)
    ddlForm.value = { name: data.name, content: data.content }
    ddlDialogVisible.value = true
  } catch (e) {
    ElMessage.error('读取文件失败')
  }
}

async function saveDDL() {
  ddlSaving.value = true
  try {
    await knowledge.updateDDL(ddlForm.value.name, ddlForm.value.content)
    ElMessage.success('保存成功')
    ddlDialogVisible.value = false
    loadAll()
  } catch (e) {
    ElMessage.error('保存失败')
  } finally {
    ddlSaving.value = false
  }
}

async function deleteDDL(name) {
  await ElMessageBox.confirm(`确定删除 DDL 文件: ${name}?`, '确认')
  try {
    await knowledge.deleteDDL(name)
    ElMessage.success('删除成功')
    loadAll()
  } catch (e) {
    ElMessage.error('删除失败')
  }
}

function onDDLSelectChange(rows) {
  ddlSelected.value = rows
}

async function batchDeleteDDL() {
  const names = ddlSelected.value.map(r => r.name)
  await ElMessageBox.confirm(`确定删除以下 ${names.length} 个 DDL 文件？\n${names.join('\n')}`, '批量删除确认')
  try {
    await Promise.all(names.map(n => knowledge.deleteDDL(n)))
    ElMessage.success(`成功删除 ${names.length} 个文件`)
    ddlSelected.value = []
    loadAll()
  } catch (e) {
    ElMessage.error('批量删除失败')
    loadAll()
  }
}

// ─── Docs ───────────────────────────────────────────────────────────────

function beforeDocUpload(file) {
  const ok = file.name.endsWith('.txt') || file.name.endsWith('.docx')
  if (!ok) ElMessage.error('只支持 .txt / .docx 文件')
  return ok
}

async function uploadDoc(option) {
  try {
    await knowledge.uploadDoc(option.file)
    ElMessage.success('上传成功')
    loadAll()
  } catch (e) {
    ElMessage.error('上传失败: ' + (e.response?.data?.detail || e.message))
  }
}

async function editDoc(row) {
  try {
    const { data } = await knowledge.getDocFile(row.name)
    docForm.value = { name: data.name, content: data.content }
    docDialogVisible.value = true
  } catch (e) {
    ElMessage.error('读取文件失败')
  }
}

async function saveDoc() {
  docSaving.value = true
  try {
    await knowledge.updateDoc(docForm.value.name, docForm.value.content)
    ElMessage.success('保存成功')
    docDialogVisible.value = false
    loadAll()
  } catch (e) {
    ElMessage.error('保存失败')
  } finally {
    docSaving.value = false
  }
}

async function deleteDoc(name) {
  await ElMessageBox.confirm(`确定删除文档: ${name}?`, '确认')
  try {
    await knowledge.deleteDoc(name)
    ElMessage.success('删除成功')
    loadAll()
  } catch (e) {
    ElMessage.error('删除失败')
  }
}

function onDocSelectChange(rows) {
  docSelected.value = rows
}

async function batchDeleteDoc() {
  const names = docSelected.value.map(r => r.name)
  await ElMessageBox.confirm(`确定删除以下 ${names.length} 个文档？\n${names.join('\n')}`, '批量删除确认')
  try {
    await Promise.all(names.map(n => knowledge.deleteDoc(n)))
    ElMessage.success(`成功删除 ${names.length} 个文件`)
    docSelected.value = []
    loadAll()
  } catch (e) {
    ElMessage.error('批量删除失败')
    loadAll()
  }
}

// ─── SQL Pairs ──────────────────────────────────────────────────────────

function showCreateSqlPair() {
  sqlPairEditing.value = false
  sqlPairForm.value = { question: '', template_sql: '', _file: '', _index: -1 }
  sqlPairDialogVisible.value = true
}

function editSqlPair(row) {
  sqlPairEditing.value = true
  sqlPairForm.value = { ...row }
  sqlPairDialogVisible.value = true
}

async function saveSqlPair() {
  if (!sqlPairForm.value.question.trim() || !sqlPairForm.value.template_sql.trim()) {
    ElMessage.warning('请填写用户问题和 SQL 模板')
    return
  }
  sqlPairSaving.value = true
  try {
    if (sqlPairEditing.value && sqlPairForm.value._file) {
      await sqlPairsApi.update(sqlPairForm.value._file, sqlPairForm.value._index, {
        question: sqlPairForm.value.question,
        template_sql: sqlPairForm.value.template_sql,
      })
      ElMessage.success('更新成功')
    } else {
      await sqlPairsApi.create({
        question: sqlPairForm.value.question,
        template_sql: sqlPairForm.value.template_sql,
      })
      ElMessage.success('新增成功')
    }
    sqlPairDialogVisible.value = false
    loadAll()
  } catch (e) {
    ElMessage.error('保存失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    sqlPairSaving.value = false
  }
}

async function deleteSqlPair(row) {
  await ElMessageBox.confirm(`确定删除该 SQL 模板对？\n问题：${row.question}`, '删除确认')
  try {
    await sqlPairsApi.delete(row._file, row._index)
    ElMessage.success('删除成功')
    loadAll()
  } catch (e) {
    ElMessage.error('删除失败')
  }
}

function beforeSqlImport(file) {
  const ok = file.name.endsWith('.yaml') || file.name.endsWith('.yml')
  if (!ok) ElMessage.error('只支持 .yaml / .yml 文件')
  return ok
}

async function importSqlPairs(option) {
  try {
    const { data } = await sqlPairsApi.import(option.file)
    ElMessage.success(`导入成功: ${data.count} 个模板对`)
    loadAll()
  } catch (e) {
    ElMessage.error('导入失败: ' + (e.response?.data?.detail || e.message))
  }
}

async function exportSqlPairs() {
  try {
    const { data } = await sqlPairsApi.export()
    const url = URL.createObjectURL(data)
    const a = document.createElement('a')
    a.href = url
    a.download = 'sql_pairs.yaml'
    a.click()
    URL.revokeObjectURL(url)
  } catch (e) {
    ElMessage.error('导出失败')
  }
}

function onSqlSelectChange(rows) {
  sqlSelected.value = rows
}

async function batchDeleteSqlPairs() {
  const items = sqlSelected.value
  await ElMessageBox.confirm(`确定删除以下 ${items.length} 个 SQL 模板对？\n${items.map(r => r.question).join('\n')}`, '批量删除确认')
  try {
    await sqlPairsApi.batchDelete(items.map(r => ({ filename: r._file, index: r._index })))
    ElMessage.success(`成功删除 ${items.length} 个模板对`)
    sqlSelected.value = []
    loadAll()
  } catch (e) {
    ElMessage.error('批量删除失败: ' + (e.response?.data?.detail || e.message))
    loadAll()
  }
}

async function startTraining() {
  await ElMessageBox.confirm('将从 SQL 模板对中提取表业务描述并写入 Neo4j，确定继续？', '语料训练确认')
  training.value = true
  trainProgress.value = { status: 'running', percentage: 0, stepMessage: '正在启动...', message: '' }
  trainResult.value = { tables_updated: 0, descriptions_added: 0, descriptions_skipped: 0 }
  trainResultVisible.value = true
  try {
    const { data } = await sqlPairsApi.train()
    if (data.ok && data.task_id) {
      startTrainPolling(data.task_id)
    }
  } catch (e) {
    ElMessage.error('启动训练任务失败: ' + (e.response?.data?.detail || e.message))
    training.value = false
    trainProgress.value.status = 'failed'
    trainProgress.value.message = e.message
  }
}

function startTrainPolling(taskId) {
  if (trainPollTimer) clearInterval(trainPollTimer)
  trainPollTimer = setInterval(async () => {
    try {
      const { data } = await sqlPairsApi.trainStatus(taskId)
      trainProgress.value = {
        status: data.status,
        percentage: data.total_steps > 0 ? Math.round((data.current_step / data.total_steps) * 100) : 0,
        stepMessage: data.step_message || '',
        message: data.message || '',
      }
      if (data.result) {
        trainResult.value = data.result
      }
      if (data.status === 'completed' || data.status === 'failed') {
        clearInterval(trainPollTimer)
        trainPollTimer = null
        training.value = false
        if (data.status === 'completed') {
          trainProgress.value.percentage = 100
          ElMessage.success('语料训练完成')
        } else {
          ElMessage.error('训练失败: ' + (data.message || '未知错误'))
        }
      }
    } catch (e) {
      clearInterval(trainPollTimer)
      trainPollTimer = null
      training.value = false
      trainProgress.value.status = 'failed'
      trainProgress.value.message = e.message
    }
  }, 2000)
}

// ─── Sync to Neo4j ──────────────────────────────────────────────────────

async function syncToNeo4j() {
  await ElMessageBox.confirm('确定同步知识库到 Neo4j？这将清空现有图谱数据并重新写入。', '同步确认')
  syncing.value = true
  syncProgress.value = { status: 'running', percentage: 0, stepMessage: '正在启动...', message: '' }
  syncResultVisible.value = true
  try {
    const { data } = await knowledge.syncToNeo4j()
    if (data.ok && data.task_id) {
      startSyncPolling(data.task_id)
    }
  } catch (e) {
    ElMessage.error('启动同步任务失败: ' + (e.response?.data?.detail || e.message))
    syncing.value = false
    syncProgress.value.status = 'failed'
    syncProgress.value.message = e.message
  }
}

function startSyncPolling(taskId) {
  if (syncPollTimer) clearInterval(syncPollTimer)
  syncPollTimer = setInterval(async () => {
    try {
      const { data } = await knowledge.getSyncTaskStatus(taskId)
      syncProgress.value = {
        status: data.status,
        percentage: data.total_steps > 0 ? Math.round((data.current_step / data.total_steps) * 100) : 0,
        stepMessage: data.step_message || '',
        message: data.message || '',
      }
      if (data.result) {
        syncResult.value = data.result
      }
      if (data.status === 'completed' || data.status === 'failed') {
        clearInterval(syncPollTimer)
        syncPollTimer = null
        syncing.value = false
        if (data.status === 'completed') {
          syncProgress.value.percentage = 100
          ElMessage.success('同步完成')
          loadAll()
        } else {
          ElMessage.error('同步失败: ' + (data.message || '未知错误'))
        }
      }
    } catch (e) {
      clearInterval(syncPollTimer)
      syncPollTimer = null
      syncing.value = false
      syncProgress.value.status = 'failed'
      ElMessage.error('查询同步状态失败')
    }
  }, 2000)
}

// ─── Generate Docs ──────────────────────────────────────────────────────

async function exportGraph() {
  exporting.value = true
  try {
    const { data } = await knowledge.exportGraph()
    const url = URL.createObjectURL(data)
    const a = document.createElement('a')
    const now = new Date()
    const dateStr = `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, '0')}${String(now.getDate()).padStart(2, '0')}`
    a.href = url
    a.download = `neo4j_knowledge_${dateStr}.xlsx`
    a.click()
    URL.revokeObjectURL(url)
    ElMessage.success('导出成功')
  } catch (e) {
    ElMessage.error('导出失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    exporting.value = false
  }
}

function beforeGraphImport(file) {
  if (!file.name.endsWith('.xlsx')) {
    ElMessage.error('只支持 .xlsx 文件')
    return false
  }
  return true
}

async function importGraph(option) {
  await ElMessageBox.confirm(
    '导入将全量覆盖当前 Neo4j 中的所有数据，此操作不可撤销。是否继续？',
    '导入确认',
    { type: 'warning' }
  )
  importing.value = true
  try {
    const { data } = await knowledge.importGraph(option.file)
    ElMessage.success('导入成功')
    if (data.stats) {
      importResult.value = data.stats
      importResultVisible.value = true
    }
  } catch (e) {
    ElMessage.error('导入失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    importing.value = false
  }
}

async function backupGraph() {
  backingUp.value = true
  try {
    const { data } = await knowledge.backupGraph()
    ElMessage.success(`备份成功: ${data.filename}`)
  } catch (e) {
    ElMessage.error('备份失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    backingUp.value = false
  }
}

async function showRestoreDialog() {
  try {
    const { data } = await knowledge.listGraphBackups()
    backupList.value = data || []
    selectedBackup.value = null
    restoreDialogVisible.value = true
  } catch (e) {
    ElMessage.error('加载备份列表失败')
  }
}

async function restoreGraph() {
  if (!selectedBackup.value) return
  await ElMessageBox.confirm(
    `确定从备份 "${selectedBackup.value.filename}" 恢复？这将全量覆盖当前 Neo4j 数据。`,
    '恢复确认',
    { type: 'warning' }
  )
  restoring.value = true
  try {
    const { data } = await knowledge.restoreGraph(selectedBackup.value.filename)
    ElMessage.success('恢复成功')
    restoreDialogVisible.value = false
    if (data.stats) {
      importResult.value = data.stats
      importResultVisible.value = true
    }
  } catch (e) {
    ElMessage.error('恢复失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    restoring.value = false
  }
}

let pollTimer = null

async function generateAllDocs() {
  await ElMessageBox.confirm('确定为所有 DDL 文件生成业务文档？这将调用 LLM 生成文档，可能需要一些时间。', '生成确认')
  generatingAll.value = true
  try {
    const { data } = await knowledge.generateAllDocs()
    if (data.ok && data.task_id) {
      ElMessage.info('任务已启动，请等待完成...')
      // 开始轮询任务状态
      startPolling(data.task_id)
    }
  } catch (e) {
    ElMessage.error('启动任务失败: ' + (e.response?.data?.detail || e.message))
    generatingAll.value = false
  }
}

function startPolling(taskId) {
  // 清除之前的定时器
  if (pollTimer) clearInterval(pollTimer)

  // 每 2 秒轮询一次
  pollTimer = setInterval(async () => {
    try {
      const { data } = await knowledge.getGenerateTaskStatus(taskId)

      // 更新进度
      generateResult.value = {
        total: data.total,
        success: data.success,
        failed: data.failed,
        results: data.results || [],
        status: data.status,
        message: data.message,
        progress: data.total > 0 ? Math.round((data.completed / data.total) * 100) : 0,
      }
      generateResultVisible.value = true

      // 检查是否完成
      if (data.status === 'completed' || data.status === 'failed') {
        clearInterval(pollTimer)
        pollTimer = null
        generatingAll.value = false
        loadAll()

        if (data.status === 'completed') {
          ElMessage.success(`文档生成完成: ${data.success} 成功, ${data.failed} 失败`)
        } else {
          ElMessage.error('任务失败: ' + (data.message || '未知错误'))
        }
      }
    } catch (e) {
      clearInterval(pollTimer)
      pollTimer = null
      generatingAll.value = false
      ElMessage.error('查询任务状态失败')
    }
  }, 2000)
}

async function generateSingleDoc(ddlName) {
  const tableName = ddlName.replace(/\.(txt|sql)$/i, '')
  await ElMessageBox.confirm(`确定为表 "${tableName}" 生成业务文档？`, '生成确认')
  generatingMap.value[ddlName] = true
  try {
    const { data } = await knowledge.generateDoc(ddlName)
    ElMessage.success(`文档生成成功: ${data.name}`)
    loadAll()
  } catch (e) {
    ElMessage.error('生成失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    generatingMap.value[ddlName] = false
  }
}
</script>

<style scoped>
.admin-page { padding: 24px; height: 100vh; overflow-y: auto; }
.page-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; }
.page-header h2 { margin: 0; color: #303133; }
.header-actions { display: flex; gap: 8px; align-items: center; }
.toolbar { display: flex; gap: 12px; margin-bottom: 16px; }
</style>
