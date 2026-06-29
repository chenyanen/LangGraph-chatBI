<template>
  <div class="admin-page">
    <div class="page-header">
      <h2>指标管理</h2>
      <el-button type="warning" :loading="generating" @click="generateMetrics">
        <el-icon><MagicStick /></el-icon>自动生成指标
      </el-button>
    </div>

    <el-tabs v-model="activeTab" type="border-card">
      <!-- Basic Metrics -->
      <el-tab-pane label="基础指标" name="basic">
        <div class="toolbar">
          <el-input v-model="basicSearch" placeholder="搜索指标..." clearable style="width:300px" />
          <el-button type="primary" @click="showCreateFile('basic')">新建指标文件</el-button>
          <el-upload :show-file-list="false" :before-upload="(f) => beforeUpload(f, 'basic')" :http-request="(o) => uploadFile(o, 'basic')" accept=".yaml,.yml">
            <el-button>上传文件</el-button>
          </el-upload>
        </div>
        <el-table :data="filteredBasicFiles" border stripe>
          <el-table-column prop="name" label="文件名" width="200" />
          <el-table-column prop="metric_count" label="指标数量" width="100" />
          <el-table-column label="大小" width="100">
            <template #default="{ row }">{{ formatSize(row.size) }}</template>
          </el-table-column>
          <el-table-column label="修改时间" width="180">
            <template #default="{ row }">{{ formatTime(row.modified) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="220" fixed="right">
            <template #default="{ row }">
              <el-button size="small" @click="editFile('basic', row.name)">编辑</el-button>
              <el-button size="small" type="danger" @click="deleteFile('basic', row.name)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- Composite Metrics -->
      <el-tab-pane label="复合指标" name="composite">
        <div class="toolbar">
          <el-input v-model="compositeSearch" placeholder="搜索指标..." clearable style="width:300px" />
          <el-button type="primary" @click="showCreateFile('composite')">新建指标文件</el-button>
          <el-upload :show-file-list="false" :before-upload="(f) => beforeUpload(f, 'composite')" :http-request="(o) => uploadFile(o, 'composite')" accept=".yaml,.yml">
            <el-button>上传文件</el-button>
          </el-upload>
        </div>
        <el-table :data="filteredCompositeFiles" border stripe>
          <el-table-column prop="name" label="文件名" width="200" />
          <el-table-column prop="metric_count" label="指标数量" width="100" />
          <el-table-column label="大小" width="100">
            <template #default="{ row }">{{ formatSize(row.size) }}</template>
          </el-table-column>
          <el-table-column label="修改时间" width="180">
            <template #default="{ row }">{{ formatTime(row.modified) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="220" fixed="right">
            <template #default="{ row }">
              <el-button size="small" @click="editFile('composite', row.name)">编辑</el-button>
              <el-button size="small" type="danger" @click="deleteFile('composite', row.name)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>
    </el-tabs>

    <!-- Edit Metrics Dialog -->
    <el-dialog v-model="editDialogVisible" :title="editDialogTitle" width="90%" top="5vh">
      <div class="metrics-editor">
        <div v-for="(metric, index) in editForm.metrics" :key="index" class="metric-card">
          <div class="metric-header">
            <span class="metric-index">#{{ index + 1 }}</span>
            <el-button type="danger" size="small" text @click="removeMetric(index)">删除</el-button>
          </div>
          <el-form label-width="100px" size="small">
            <el-row :gutter="16">
              <el-col :span="12">
                <el-form-item label="指标名称">
                  <el-input v-model="metric.name" placeholder="如：覆冰线路条数" />
                </el-form-item>
              </el-col>
              <el-col :span="12">
                <el-form-item label="单位">
                  <el-input v-model="metric.unit" placeholder="如：条、%" />
                </el-form-item>
              </el-col>
            </el-row>
            <el-form-item label="描述">
              <el-input v-model="metric.description" placeholder="指标说明" />
            </el-form-item>
            <el-form-item v-if="editCategory === 'basic'" label="数据表">
              <el-input v-model="metric.table" placeholder="如：ods_fb_iceinfo" />
            </el-form-item>
            <el-form-item label="计算公式">
              <el-input v-model="metric.formula" :placeholder="editCategory === 'basic' ? '如：COUNT(DISTINCT line_id)' : '如：{覆冰线路条数} / {总线路条数} * 100'" />
            </el-form-item>
            <el-form-item v-if="editCategory === 'basic'" label="筛选条件">
              <div v-for="(cond, ci) in metric.conditions" :key="ci" class="condition-row">
                <el-input v-model="metric.conditions[ci]" placeholder="如：ice_thickness > 0" style="flex:1" />
                <el-button type="danger" text @click="metric.conditions.splice(ci, 1)">删除</el-button>
              </div>
              <el-button size="small" @click="metric.conditions.push('')">添加条件</el-button>
            </el-form-item>
            <el-form-item v-if="editCategory === 'composite'" label="依赖指标">
              <div v-for="(dep, di) in metric.dependencies" :key="di" class="condition-row">
                <el-input v-model="metric.dependencies[di]" placeholder="基础指标名称" style="flex:1" />
                <el-button type="danger" text @click="metric.dependencies.splice(di, 1)">删除</el-button>
              </div>
              <el-button size="small" @click="metric.dependencies.push('')">添加依赖</el-button>
            </el-form-item>
            <el-form-item label="维度">
              <el-tag v-for="(dim, di) in metric.dimensions" :key="di" closable @close="metric.dimensions.splice(di, 1)" style="margin-right:8px">
                {{ dim }}
              </el-tag>
              <el-input v-if="showDimensionInput === index" v-model="newDimension" size="small" style="width:120px" @keyup.enter="addDimension(index)" @blur="addDimension(index)" />
              <el-button v-else size="small" @click="showDimensionInput = index">+ 添加</el-button>
            </el-form-item>
          </el-form>
          <el-divider v-if="index < editForm.metrics.length - 1" />
        </div>
      </div>
      <template #footer>
        <el-button @click="addMetric">添加指标</el-button>
        <el-button @click="editDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="editSaving" @click="saveMetrics">保存</el-button>
      </template>
    </el-dialog>

    <!-- Create File Dialog -->
    <el-dialog v-model="createDialogVisible" title="新建指标文件" width="500px">
      <el-form label-width="80px">
        <el-form-item label="分类">
          <el-select v-model="createCategory" disabled>
            <el-option label="基础指标" value="basic" />
            <el-option label="复合指标" value="composite" />
          </el-select>
        </el-form-item>
        <el-form-item label="文件名">
          <el-input v-model="createFileName" placeholder="如：覆冰指标" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="createSaving" @click="createNewFile">创建</el-button>
      </template>
    </el-dialog>

    <!-- Generate Result Dialog -->
    <el-dialog v-model="generateResultVisible" title="指标生成" width="600px" :close-on-click-modal="false">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="状态">
          <el-tag :type="generateProgress.status === 'completed' ? 'success' : generateProgress.status === 'failed' ? 'danger' : 'warning'">
            {{ generateProgress.status === 'completed' ? '已完成' : generateProgress.status === 'failed' ? '失败' : '生成中...' }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="进度">
          <el-progress :percentage="generateProgress.percentage" :status="generateProgress.status === 'completed' ? 'success' : ''" />
        </el-descriptions-item>
        <el-descriptions-item label="当前步骤">{{ generateProgress.stepMessage }}</el-descriptions-item>
      </el-descriptions>
      <div v-if="generateProgress.status === 'completed' && generateResult.domain_name" style="margin-top: 12px;">
        <el-descriptions :column="1" border size="small">
          <el-descriptions-item label="业务场景">{{ generateResult.domain_name }}</el-descriptions-item>
          <el-descriptions-item label="基础指标">{{ generateResult.basic_metrics?.length || 0 }} 个</el-descriptions-item>
          <el-descriptions-item label="复合指标">{{ generateResult.composite_metrics?.length || 0 }} 个</el-descriptions-item>
        </el-descriptions>
        <div v-if="generateResult.basic_file" style="margin-top: 8px;">
          <el-tag type="success">基础指标已保存: {{ generateResult.basic_file }}</el-tag>
        </div>
        <div v-if="generateResult.composite_file" style="margin-top: 8px;">
          <el-tag type="success">复合指标已保存: {{ generateResult.composite_file }}</el-tag>
        </div>
        <el-divider />
        <h4>生成的指标预览</h4>
        <el-collapse>
          <el-collapse-item v-if="generateResult.basic_metrics?.length" title="基础指标">
            <div v-for="(m, i) in generateResult.basic_metrics" :key="i" class="metric-preview">
              <strong>{{ m.name }}</strong> ({{ m.unit }}): {{ m.description }}
              <br><code>{{ m.formula }}</code>
            </div>
          </el-collapse-item>
          <el-collapse-item v-if="generateResult.composite_metrics?.length" title="复合指标">
            <div v-for="(m, i) in generateResult.composite_metrics" :key="i" class="metric-preview">
              <strong>{{ m.name }}</strong> ({{ m.unit }}): {{ m.description }}
              <br><code>{{ m.formula }}</code>
            </div>
          </el-collapse-item>
        </el-collapse>
      </div>
      <div v-if="generateProgress.message" style="margin-top: 12px;">
        <el-alert :title="generateProgress.message" :type="generateProgress.status === 'failed' ? 'error' : 'info'" show-icon />
      </div>
      <template #footer>
        <el-button type="primary" :disabled="generating" @click="generateResultVisible = false; loadAll()">
          {{ generating ? '请等待...' : '确定' }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { MagicStick } from '@element-plus/icons-vue'
import { metrics as metricsApi } from '../../api/index.js'

const activeTab = ref('basic')
const generating = ref(false)

// Generate result
const generateResultVisible = ref(false)
const generateResult = ref({})
const generateProgress = ref({ status: '', percentage: 0, stepMessage: '', message: '' })
let metricsPollTimer = null
const basicSearch = ref('')
const compositeSearch = ref('')

// File lists
const basicFiles = ref([])
const compositeFiles = ref([])

const filteredBasicFiles = computed(() =>
  basicFiles.value.filter(f => !basicSearch.value || f.name.includes(basicSearch.value))
)
const filteredCompositeFiles = computed(() =>
  compositeFiles.value.filter(f => !compositeSearch.value || f.name.includes(compositeSearch.value))
)

// Edit dialog
const editDialogVisible = ref(false)
const editSaving = ref(false)
const editCategory = ref('')
const editFileName = ref('')
const editForm = ref({ metrics: [] })
const showDimensionInput = ref(-1)
const newDimension = ref('')

const editDialogTitle = computed(() => {
  const cat = editCategory.value === 'basic' ? '基础指标' : '复合指标'
  return `编辑${cat}: ${editFileName.value}`
})

// Create dialog
const createDialogVisible = ref(false)
const createSaving = ref(false)
const createCategory = ref('basic')
const createFileName = ref('')

onMounted(() => { loadAll() })

async function loadAll() {
  try {
    const { data } = await metricsApi.getAll()
    basicFiles.value = data.basic || []
    compositeFiles.value = data.composite || []
  } catch (e) {
    ElMessage.error('加载指标失败: ' + e.message)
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

function getEmptyMetric(category) {
  if (category === 'basic') {
    return {
      name: '',
      description: '',
      table: '',
      formula: '',
      conditions: [],
      unit: '',
      dimensions: [],
    }
  }
  return {
    name: '',
    description: '',
    formula: '',
    dependencies: [],
    unit: '',
    dimensions: [],
  }
}

async function editFile(category, name) {
  editCategory.value = category
  editFileName.value = name
  try {
    const { data } = await metricsApi.get(category, name)
    editForm.value = { metrics: data.metrics || [] }
    editDialogVisible.value = true
  } catch (e) {
    ElMessage.error('读取指标文件失败')
  }
}

function addMetric() {
  editForm.value.metrics.push(getEmptyMetric(editCategory.value))
}

function removeMetric(index) {
  editForm.value.metrics.splice(index, 1)
}

function addDimension(metricIndex) {
  if (newDimension.value.trim()) {
    editForm.value.metrics[metricIndex].dimensions.push(newDimension.value.trim())
    newDimension.value = ''
  }
  showDimensionInput.value = -1
}

async function saveMetrics() {
  editSaving.value = true
  try {
    await metricsApi.update(editCategory.value, editFileName.value, editForm.value.metrics)
    ElMessage.success('保存成功')
    editDialogVisible.value = false
    loadAll()
  } catch (e) {
    ElMessage.error('保存失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    editSaving.value = false
  }
}

function showCreateFile(category) {
  createCategory.value = category
  createFileName.value = ''
  createDialogVisible.value = true
}

async function createNewFile() {
  if (!createFileName.value.trim()) {
    ElMessage.warning('请输入文件名')
    return
  }
  createSaving.value = true
  try {
    await metricsApi.create(createCategory.value, createFileName.value.trim(), [])
    ElMessage.success('创建成功')
    createDialogVisible.value = false
    loadAll()
  } catch (e) {
    ElMessage.error('创建失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    createSaving.value = false
  }
}

async function deleteFile(category, name) {
  await ElMessageBox.confirm(`确定删除指标文件: ${name}?`, '确认')
  try {
    await metricsApi.delete(category, name)
    ElMessage.success('删除成功')
    loadAll()
  } catch (e) {
    ElMessage.error('删除失败')
  }
}

function beforeUpload(file, category) {
  const ok = file.name.endsWith('.yaml') || file.name.endsWith('.yml')
  if (!ok) ElMessage.error('只支持 .yaml / .yml 文件')
  return ok
}

async function uploadFile(option, category) {
  try {
    const content = await option.file.text()
    const yaml = await import('js-yaml')
    const data = yaml.load(content)
    if (!Array.isArray(data)) {
      ElMessage.error('文件格式错误：指标文件必须是 YAML 数组')
      return
    }
    const name = option.file.name.replace(/\.(yaml|yml)$/, '')
    await metricsApi.create(category, name, data)
    ElMessage.success('上传成功')
    loadAll()
  } catch (e) {
    ElMessage.error('上传失败: ' + (e.response?.data?.detail || e.message))
  }
}

// ─── Generate Metrics ───────────────────────────────────────────────────

async function generateMetrics() {
  await ElMessageBox.confirm(
    '将根据 DDL 和业务文档自动生成指标，生成的指标会追加到现有指标中。是否继续？',
    '生成确认',
    { confirmButtonText: '开始生成', cancelButtonText: '取消' }
  )

  generating.value = true
  generateProgress.value = { status: 'running', percentage: 0, stepMessage: '正在启动...', message: '' }
  generateResultVisible.value = true
  try {
    const { data } = await metricsApi.generate()
    if (data.ok && data.task_id) {
      startMetricsPolling(data.task_id)
    }
  } catch (e) {
    ElMessage.error('启动生成任务失败: ' + (e.response?.data?.detail || e.message))
    generating.value = false
    generateProgress.value.status = 'failed'
    generateProgress.value.message = e.message
  }
}

function startMetricsPolling(taskId) {
  if (metricsPollTimer) clearInterval(metricsPollTimer)
  metricsPollTimer = setInterval(async () => {
    try {
      const { data } = await metricsApi.getGenerateTaskStatus(taskId)
      generateProgress.value = {
        status: data.status,
        percentage: data.total_steps > 0 ? Math.round((data.current_step / data.total_steps) * 100) : 0,
        stepMessage: data.step_message || '',
        message: data.message || '',
      }
      if (data.result) {
        generateResult.value = data.result
      }
      if (data.status === 'completed' || data.status === 'failed') {
        clearInterval(metricsPollTimer)
        metricsPollTimer = null
        generating.value = false
        if (data.status === 'completed') {
          generateProgress.value.percentage = 100
          ElMessage.success('指标生成成功')
          loadAll()
        } else {
          ElMessage.error('生成失败: ' + (data.message || '未知错误'))
        }
      }
    } catch (e) {
      clearInterval(metricsPollTimer)
      metricsPollTimer = null
      generating.value = false
      generateProgress.value.status = 'failed'
      ElMessage.error('查询生成状态失败')
    }
  }, 2000)
}
</script>

<style scoped>
.admin-page { padding: 24px; height: 100vh; overflow-y: auto; }
.page-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; }
.page-header h2 { margin: 0; color: #303133; }
.toolbar { display: flex; gap: 12px; margin-bottom: 16px; }
.metrics-editor { max-height: 65vh; overflow-y: auto; padding: 0 8px; }
.metric-card { background: #f8f9fa; border-radius: 8px; padding: 16px; margin-bottom: 12px; }
.metric-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.metric-index { font-weight: bold; color: #409eff; }
.condition-row { display: flex; gap: 8px; margin-bottom: 8px; }
.metric-preview { padding: 8px; background: #f5f7fa; border-radius: 4px; margin-bottom: 8px; }
.metric-preview code { color: #409eff; font-size: 12px; }
</style>
