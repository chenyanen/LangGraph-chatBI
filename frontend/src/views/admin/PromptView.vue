<template>
  <div class="admin-page">
    <div class="page-header">
      <h2>Prompt 模板管理</h2>
      <div class="header-actions">
        <el-button type="warning" :loading="analyzing" @click="analyzeBusiness">
          <el-icon><MagicStick /></el-icon>分析业务场景
        </el-button>
        <el-button @click="showBackups">
          <el-icon><FolderOpened /></el-icon>备份管理
        </el-button>
      </div>
    </div>

    <el-container style="height: calc(100vh - 160px); border: 1px solid #e4e7ed; border-radius: 4px;">
      <!-- File list -->
      <el-aside width="280px" style="border-right: 1px solid #e4e7ed; overflow-y: auto;">
        <div style="padding: 12px;">
          <el-input v-model="search" placeholder="搜索..." clearable size="small" />
        </div>
        <el-menu :default-active="activeFile" @select="loadFile">
          <el-menu-item v-for="f in filteredFiles" :key="f" :index="f">
            <el-icon><Document /></el-icon>
            <span>{{ f }}</span>
          </el-menu-item>
        </el-menu>
      </el-aside>

      <!-- Editor -->
      <el-main style="display: flex; flex-direction: column; padding: 0;">
        <div v-if="activeFile" class="editor-toolbar">
          <span style="font-weight: 600;">{{ activeFile }}</span>
          <div>
            <el-button size="small" @click="resetContent">重置</el-button>
            <el-button size="small" type="primary" :loading="saving" @click="saveContent">保存</el-button>
          </div>
        </div>
        <div v-if="activeFile" class="editor-body">
          <el-input
            v-model="content"
            type="textarea"
            :autosize="false"
            class="editor-textarea"
          />
        </div>
        <div v-else style="display: flex; align-items: center; justify-content: center; height: 100%; color: #909399;">
          请从左侧选择一个 Prompt 文件，或点击"分析业务场景"自动生成
        </div>
      </el-main>
    </el-container>

    <!-- Template Selection Dialog (step 1) -->
    <el-dialog v-model="templateSelectVisible" title="选择要生成的 Prompt 模板" width="600px" :close-on-click-modal="false">
      <p style="color: #909399; font-size: 13px; margin-bottom: 16px;">
        勾选需要根据业务场景重新生成的 Prompt 模板，然后点击"开始分析"。
      </p>
      <el-checkbox v-model="selectAllTemplates" @change="onSelectAllChange" style="margin-bottom: 12px;">全选</el-checkbox>
      <el-checkbox-group v-model="selectedTemplates" style="display: flex; flex-direction: column; gap: 12px;">
        <el-checkbox v-for="t in availableTemplates" :key="t.value" :label="t.value" border style="height: auto; padding: 12px;">
          <div>
            <div style="font-weight: 600;">{{ t.value }}</div>
            <div style="color: #909399; font-size: 12px; margin-top: 2px;">{{ t.desc }}</div>
          </div>
        </el-checkbox>
      </el-checkbox-group>
      <template #footer>
        <el-button @click="templateSelectVisible = false">取消</el-button>
        <el-button type="primary" :loading="analyzing" :disabled="!selectedTemplates.length" @click="startAnalysis">
          开始分析 ({{ selectedTemplates.length }})
        </el-button>
      </template>
    </el-dialog>

    <!-- Analysis Progress Dialog -->
    <el-dialog v-model="analyzingVisible" title="业务场景分析" width="500px" :close-on-click-modal="false" :close-on-press-escape="false" :show-close="false">
      <div style="text-align: center; padding: 20px 0;">
        <el-icon :size="48" color="#409eff" class="rotating"><Loading /></el-icon>
        <h3 style="margin-top: 16px; color: #303133;">正在分析业务场景...</h3>
        <p style="color: #909399; font-size: 13px; margin-top: 8px;">
          正在从 Neo4j 图谱读取表结构，调用 LLM 分析中，请稍候
        </p>
        <el-steps :active="analyzeStep" direction="vertical" style="max-width: 300px; margin: 24px auto 0; text-align: left;">
          <el-step title="读取图谱数据" description="从 Neo4j 加载表结构和关系" />
          <el-step title="LLM 分析" description="识别业务领域、实体和规则" />
          <el-step title="生成结果" description="整理分析结果" />
        </el-steps>
      </div>
    </el-dialog>

    <!-- Business Scene Analysis Result Dialog (step 2) -->
    <el-dialog v-model="sceneDialogVisible" title="业务场景分析结果" width="800px" :close-on-click-modal="false">
      <el-form label-width="100px">
        <el-form-item label="业务领域">
          <el-input v-model="scene.domain_name" placeholder="如：电力覆冰、地铁运营" />
        </el-form-item>
        <el-form-item label="领域描述">
          <el-input v-model="scene.domain_desc" type="textarea" :rows="3" placeholder="业务领域的核心业务和数据范围" />
        </el-form-item>
        <el-form-item label="核心实体">
          <el-input v-model="scene.core_entities" type="textarea" :rows="6" placeholder="实体类型定义（markdown 表格格式）" />
        </el-form-item>
        <el-form-item label="典型问题">
          <el-input v-model="scene.typical_queries" type="textarea" :rows="4" placeholder="典型用户问题示例" />
        </el-form-item>
        <el-form-item label="业务规则">
          <el-input v-model="scene.business_rules" type="textarea" :rows="4" placeholder="关键业务规则" />
        </el-form-item>
        <el-form-item label="表间关系">
          <el-input v-model="scene.table_relations" type="textarea" :rows="4" placeholder="主要表间关系说明" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="sceneDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="generating" @click="generatePrompts">
          生成 Prompt ({{ selectedTemplates.length }})
        </el-button>
      </template>
    </el-dialog>

    <!-- Generate Result Dialog -->
    <el-dialog v-model="resultDialogVisible" title="生成结果" width="500px">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="备份路径">{{ generateResult.backup_path }}</el-descriptions-item>
      </el-descriptions>
      <el-table :data="generateResults" border style="margin-top: 16px;">
        <el-table-column prop="name" label="文件名" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="row.success ? 'success' : 'danger'">{{ row.success ? '成功' : '失败' }}</el-tag>
          </template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button type="primary" @click="resultDialogVisible = false; loadFiles()">确定</el-button>
      </template>
    </el-dialog>

    <!-- Backups Dialog -->
    <el-dialog v-model="backupsDialogVisible" title="备份管理" width="600px">
      <el-table :data="backups" border>
        <el-table-column prop="name" label="备份时间" width="200" />
        <el-table-column label="包含文件">
          <template #default="{ row }">{{ row.files?.join(', ') }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120">
          <template #default="{ row }">
            <el-button size="small" type="primary" @click="restoreBackup(row.path)">恢复</el-button>
          </template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button @click="backupsDialogVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { MagicStick, FolderOpened, Loading } from '@element-plus/icons-vue'
import { prompts } from '../../api/index.js'

const files = ref([])
const search = ref('')
const activeFile = ref('')
const content = ref('')
const originalContent = ref('')
const saving = ref(false)
const analyzing = ref(false)
const analyzingVisible = ref(false)
const analyzeStep = ref(0)
const generating = ref(false)

// Business scene
const sceneDialogVisible = ref(false)
const scene = ref({
  domain_name: '',
  domain_desc: '',
  core_entities: '',
  typical_queries: '',
  business_rules: '',
  table_relations: '',
})

// Template selection
const templateSelectVisible = ref(false)
const availableTemplates = [
  { value: 'ner_system.txt', desc: '命名实体识别 - 从用户问题中提取结构化实体信息' },
  { value: 'sql_generation.txt', desc: 'SQL 生成 - 根据知识库和用户问题生成 SQL 语句' },
  { value: 'sql_retry.txt', desc: 'SQL 重试 - SQL 执行失败时的修正与重生成' },
  { value: 'sub_query_decompose.txt', desc: '子问题拆解 - 将复杂问题拆解为多个可独立查询的子问题' },
]
const selectedTemplates = ref([...availableTemplates.map(t => t.value)])
const selectAllTemplates = ref(true)

// Generate result
const resultDialogVisible = ref(false)
const generateResult = ref({ backup_path: '', results: {} })

// Backups
const backupsDialogVisible = ref(false)
const backups = ref([])

const filteredFiles = computed(() =>
  files.value.filter(f => !search.value || f.includes(search.value))
)

const generateResults = computed(() => {
  const results = generateResult.value.results || {}
  // 处理对象格式 {"file.txt": true} 或数组格式 [{name: "file.txt", success: true}]
  if (Array.isArray(results)) {
    return results
  }
  return Object.entries(results).map(([name, success]) => ({ name, success }))
})

onMounted(() => {
  loadFiles()
})

async function loadFiles() {
  try {
    const { data } = await prompts.list()
    files.value = data || []
  } catch (e) {
    ElMessage.error('加载文件列表失败')
  }
}

async function loadFile(name) {
  activeFile.value = name
  try {
    const { data } = await prompts.get(name)
    content.value = data.content || ''
    originalContent.value = data.content || ''
  } catch (e) {
    ElMessage.error('加载文件失败')
  }
}

function resetContent() {
  content.value = originalContent.value
}

async function saveContent() {
  saving.value = true
  try {
    await prompts.save(activeFile.value, content.value)
    originalContent.value = content.value
    ElMessage.success('保存成功')
  } catch (e) {
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}

// ─── Business Scene Analysis ────────────────────────────────────────────

function analyzeBusiness() {
  selectedTemplates.value = [...availableTemplates.map(t => t.value)]
  selectAllTemplates.value = true
  templateSelectVisible.value = true
}

function onSelectAllChange(val) {
  selectedTemplates.value = val ? [...availableTemplates.map(t => t.value)] : []
}

async function startAnalysis() {
  if (!selectedTemplates.value.length) {
    ElMessage.warning('请至少选择一个模板')
    return
  }
  templateSelectVisible.value = false
  analyzing.value = true
  analyzingVisible.value = true
  analyzeStep.value = 0

  // Simulate progress steps
  const stepTimer1 = setTimeout(() => { analyzeStep.value = 1 }, 1500)
  const stepTimer2 = setTimeout(() => { analyzeStep.value = 2 }, 5000)

  try {
    const { data } = await prompts.analyzeBusiness()
    analyzeStep.value = 3
    // Brief delay to show completion before switching
    await new Promise(r => setTimeout(r, 500))
    scene.value = data
    analyzingVisible.value = false
    sceneDialogVisible.value = true
    ElMessage.success('分析完成，请检查并调整')
  } catch (e) {
    analyzingVisible.value = false
    ElMessage.error('分析失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    clearTimeout(stepTimer1)
    clearTimeout(stepTimer2)
    analyzing.value = false
  }
}

async function generatePrompts() {
  if (!selectedTemplates.value.length) {
    ElMessage.warning('请至少选择一个 Prompt 模板')
    return
  }
  await ElMessageBox.confirm(
    `将根据业务场景生成以下 Prompt 文件，原文件会自动备份：\n${selectedTemplates.value.join('\n')}`,
    '生成确认',
    { confirmButtonText: '生成', cancelButtonText: '取消' }
  )

  generating.value = true
  try {
    const { data } = await prompts.generatePrompts(scene.value, selectedTemplates.value)
    generateResult.value = data
    sceneDialogVisible.value = false
    resultDialogVisible.value = true
    ElMessage.success('Prompt 生成成功')
  } catch (e) {
    ElMessage.error('生成失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    generating.value = false
  }
}

// ─── Backups ────────────────────────────────────────────────────────────

async function showBackups() {
  try {
    const { data } = await prompts.listBackups()
    backups.value = data || []
    backupsDialogVisible.value = true
  } catch (e) {
    ElMessage.error('加载备份列表失败')
  }
}

async function restoreBackup(path) {
  await ElMessageBox.confirm('确定从备份恢复 Prompt 文件？当前文件将被覆盖。', '恢复确认')
  try {
    await prompts.restoreBackup(path)
    ElMessage.success('恢复成功')
    backupsDialogVisible.value = false
    loadFiles()
    if (activeFile.value) loadFile(activeFile.value)
  } catch (e) {
    ElMessage.error('恢复失败')
  }
}
</script>

<style scoped>
.admin-page { padding: 24px; }
.page-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; }
.page-header h2 { margin: 0; color: #303133; }
.header-actions { display: flex; gap: 12px; }
.editor-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 16px;
  background: #f5f7fa;
  border-bottom: 1px solid #e4e7ed;
}
.editor-body {
  flex: 1;
  padding: 12px;
  display: flex;
  overflow: hidden;
}
.editor-textarea {
  flex: 1;
  font-family: monospace;
  font-size: 13px;
}
.editor-textarea :deep(.el-textarea__inner) {
  height: 100% !important;
  resize: none;
}
.rotating {
  animation: rotate 2s linear infinite;
}
@keyframes rotate {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
