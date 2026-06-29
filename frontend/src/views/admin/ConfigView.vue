<template>
  <div class="admin-page">
    <h2>系统配置</h2>
    <el-form :model="form" label-width="140px" style="max-width: 700px;" v-loading="loading">
      <el-divider content-position="left">LLM 大模型配置</el-divider>
      <el-form-item label="API Base URL">
        <el-input v-model="form.llm_base_url" placeholder="http://36.141.20.242:8081/v1" />
      </el-form-item>
      <el-form-item label="模型名称">
        <el-input v-model="form.llm_model" placeholder="qwen3.6-35b-a3b" />
      </el-form-item>
      <el-form-item label="API Key">
        <el-input v-model="form.llm_api_key" type="password" show-password />
      </el-form-item>

      <el-divider content-position="left">数据库配置</el-divider>
      <el-form-item label="MySQL Host">
        <el-input v-model="form.mysql_host" />
      </el-form-item>
      <el-form-item label="MySQL Port">
        <el-input-number v-model="form.mysql_port" :min="1" :max="65535" />
      </el-form-item>
      <el-form-item label="用户名">
        <el-input v-model="form.mysql_user" />
      </el-form-item>
      <el-form-item label="密码">
        <el-input v-model="form.mysql_password" type="password" show-password />
      </el-form-item>
      <el-form-item label="数据库名">
        <el-input v-model="form.mysql_database" />
      </el-form-item>

      <el-divider content-position="left">Redis 配置</el-divider>
      <el-form-item label="Redis Host">
        <el-input v-model="form.redis_host" />
      </el-form-item>
      <el-form-item label="Redis Port">
        <el-input-number v-model="form.redis_port" :min="1" :max="65535" />
      </el-form-item>

      <el-divider content-position="left">Robert-NER 服务</el-divider>
      <el-form-item label="Robert-NER 地址">
        <el-input v-model="form.robert_ner_service_url" placeholder="http://localhost:19101" />
      </el-form-item>

      <el-divider content-position="left">Embedding 配置</el-divider>
      <el-form-item label="Embedding 模式">
        <el-select v-model="form.embedding_mode" style="width: 100%;">
          <el-option label="Robert-NER 服务" value="robert-ner" />
          <el-option label="标准 Embedding API (OpenAI 兼容)" value="api" />
          <el-option label="本地 Ollama" value="ollama" />
        </el-select>
      </el-form-item>
      <el-form-item v-if="form.embedding_mode !== 'robert-ner'" label="API Base URL">
        <el-input v-model="form.embedding_base_url" placeholder="http://localhost:11434" />
      </el-form-item>
      <el-form-item v-if="form.embedding_mode !== 'robert-ner'" label="模型名称">
        <el-input v-model="form.embedding_model" placeholder="bge-m3" />
      </el-form-item>
      <el-form-item v-if="form.embedding_mode === 'api'" label="API Key">
        <el-input v-model="form.embedding_api_key" type="password" show-password />
      </el-form-item>

      <el-divider content-position="left">指标检索配置</el-divider>
      <el-form-item label="启用指标检索">
        <el-switch v-model="form.metric_retrieval_enabled" active-text="开启" inactive-text="关闭" />
      </el-form-item>

      <el-form-item>
        <el-button type="primary" :loading="saving" @click="saveConfig">保存配置</el-button>
        <el-button @click="testDB" :loading="testingDB">测试数据库连接</el-button>
        <el-button @click="testLLM" :loading="testingLLM">测试 LLM 连接</el-button>
        <el-button @click="testEmbedding" :loading="testingEmbedding">测试 Embedding 连接</el-button>
      </el-form-item>
    </el-form>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { config as configApi } from '../../api/index.js'

const form = ref({
  llm_base_url: '',
  llm_model: '',
  llm_api_key: '',
  mysql_host: '',
  mysql_port: 3306,
  mysql_user: '',
  mysql_password: '',
  mysql_database: '',
  redis_host: '',
  redis_port: 6379,
  robert_ner_service_url: '',
  metric_retrieval_enabled: true,
  embedding_base_url: '',
  embedding_model: 'bge-m3',
  embedding_api_key: '',
  embedding_mode: 'ollama',
})

const loading = ref(false)
const saving = ref(false)
const testingDB = ref(false)
const testingLLM = ref(false)
const testingEmbedding = ref(false)

onMounted(async () => {
  loading.value = true
  try {
    const { data } = await configApi.get()
    Object.assign(form.value, data)
  } catch (e) {
    ElMessage.error('加载配置失败')
  } finally {
    loading.value = false
  }
})

async function saveConfig() {
  saving.value = true
  try {
    await configApi.save(form.value)
    ElMessage.success('保存成功')
  } catch (e) {
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}

async function testDB() {
  testingDB.value = true
  try {
    await configApi.testDB()
    ElMessage.success('数据库连接正常')
  } catch (e) {
    ElMessage.error('数据库连接失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    testingDB.value = false
  }
}

async function testLLM() {
  testingLLM.value = true
  try {
    await configApi.testLLM()
    ElMessage.success('LLM 连接正常')
  } catch (e) {
    ElMessage.error('LLM 连接失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    testingLLM.value = false
  }
}

async function testEmbedding() {
  testingEmbedding.value = true
  try {
    const { data } = await configApi.testEmbedding()
    ElMessage.success(data.message || 'Embedding 连接正常')
  } catch (e) {
    ElMessage.error('Embedding 连接失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    testingEmbedding.value = false
  }
}
</script>

<style scoped>
.admin-page { padding: 24px; height: 100vh; overflow-y: auto; }
.admin-page h2 { margin-bottom: 20px; color: #303133; }
</style>
