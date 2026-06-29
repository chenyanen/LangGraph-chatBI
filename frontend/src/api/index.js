import axios from 'axios'

const http = axios.create({
  baseURL: '',
  timeout: 600000,
})

// Chat API
export function sendQuery(query, sessionId) {
  return http.post('/query', { query, session_id: sessionId })
}

export function getExampleQueries() {
  return http.get('/config/example-queries')
}

// Knowledge management
export const knowledge = {
  // DDL
  getDDL() { return http.get('/api/admin/knowledge/ddl') },
  getDDLFile(name) { return http.get(`/api/admin/knowledge/ddl/${encodeURIComponent(name)}`) },
  uploadDDL(file) {
    const fd = new FormData()
    fd.append('file', file)
    return http.post('/api/admin/knowledge/ddl', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
  },
  createDDL(name, content) { return http.post('/api/admin/knowledge/ddl/create', { name, content }) },
  updateDDL(name, content) { return http.put(`/api/admin/knowledge/ddl/${encodeURIComponent(name)}`, { content }) },
  deleteDDL(name) { return http.delete(`/api/admin/knowledge/ddl/${encodeURIComponent(name)}`) },
  // Docs
  getDocs() { return http.get('/api/admin/knowledge/docs') },
  getDocFile(name) { return http.get(`/api/admin/knowledge/docs/${encodeURIComponent(name)}`) },
  uploadDoc(file) {
    const fd = new FormData()
    fd.append('file', file)
    return http.post('/api/admin/knowledge/docs', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
  },
  createDoc(name, content) { return http.post('/api/admin/knowledge/docs/create', { name, content }) },
  updateDoc(name, content) { return http.put(`/api/admin/knowledge/docs/${encodeURIComponent(name)}`, { content }) },
  deleteDoc(name) { return http.delete(`/api/admin/knowledge/docs/${encodeURIComponent(name)}`) },
  // Graph sync
  syncToNeo4j() { return http.post('/api/admin/graph/sync') },
  getSyncTaskStatus(taskId) { return http.get(`/api/admin/graph/sync/status/${taskId}`) },
  // Graph export / import / backup / restore
  exportGraph() { return http.get('/api/admin/graph/export', { responseType: 'blob' }) },
  importGraph(file) {
    const fd = new FormData()
    fd.append('file', file)
    return http.post('/api/admin/graph/import', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
  },
  backupGraph() { return http.post('/api/admin/graph/backup') },
  listGraphBackups() { return http.get('/api/admin/graph/backups') },
  restoreGraph(filename) { return http.post('/api/admin/graph/restore', { filename }) },
  // Doc generation
  generateAllDocs() { return http.post('/api/admin/knowledge/generate-docs') },
  getGenerateTaskStatus(taskId) { return http.get(`/api/admin/knowledge/generate-docs/status/${taskId}`) },
  generateDoc(ddlName) { return http.post(`/api/admin/knowledge/ddl/${encodeURIComponent(ddlName)}/generate-doc`) },
}

// Metrics management
export const metrics = {
  // List all metrics (basic + composite)
  getAll() { return http.get('/api/admin/metrics') },
  // List by category
  list(category) { return http.get(`/api/admin/metrics/${category}`) },
  // Get metrics file content
  get(category, name) { return http.get(`/api/admin/metrics/${category}/${encodeURIComponent(name)}`) },
  // Create new metrics file
  create(category, name, metricsData) { return http.post(`/api/admin/metrics/${category}/${encodeURIComponent(name)}`, { metrics: metricsData }) },
  // Update metrics file
  update(category, name, metricsData) { return http.put(`/api/admin/metrics/${category}/${encodeURIComponent(name)}`, { metrics: metricsData }) },
  // Delete metrics file
  delete(category, name) { return http.delete(`/api/admin/metrics/${category}/${encodeURIComponent(name)}`) },
  // Auto generate metrics from DDL and docs
  generate() { return http.post('/api/admin/metrics/generate') },
  getGenerateTaskStatus(taskId) { return http.get(`/api/admin/metrics/generate/status/${taskId}`) },
}

// Prompt management
export const prompts = {
  list() { return http.get('/api/admin/prompts') },
  get(name) { return http.get(`/api/admin/prompts/${name}`) },
  save(name, content) { return http.put(`/api/admin/prompts/${name}`, { content }) },
  // Business scene analysis
  analyzeBusiness() { return http.post('/api/admin/business/analyze') },
  generatePrompts(scene, templates) { return http.post('/api/admin/prompts/generate', { ...scene, templates }) },
  // Backups
  listBackups() { return http.get('/api/admin/prompts/backups/list') },
  restoreBackup(path) { return http.post('/api/admin/prompts/backups/restore', { path }) },
}

// SQL Pairs management
export const sqlPairs = {
  list() { return http.get('/api/admin/sql-pairs') },
  create(data) { return http.post('/api/admin/sql-pairs', data) },
  update(filename, index, data) { return http.put(`/api/admin/sql-pairs/${encodeURIComponent(filename)}/${index}`, data) },
  delete(filename, index) { return http.delete(`/api/admin/sql-pairs/${encodeURIComponent(filename)}/${index}`) },
  batchDelete(items) { return http.post('/api/admin/sql-pairs/batch-delete', { items }) },
  import(file) {
    const fd = new FormData()
    fd.append('file', file)
    return http.post('/api/admin/sql-pairs/import', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
  },
  export() { return http.get('/api/admin/sql-pairs/export', { responseType: 'blob' }) },
  train() { return http.post('/api/admin/sql-pairs/train') },
  trainStatus(taskId) { return http.get(`/api/admin/sql-pairs/train/status/${taskId}`) },
}

// History
export const history = {
  list(params) { return http.get('/api/admin/history', { params }) },
  get(id) { return http.get(`/api/admin/history/${id}`) },
}

// Config
export const config = {
  get() { return http.get('/api/admin/config') },
  save(data) { return http.put('/api/admin/config', data) },
  testDB() { return http.post('/api/admin/config/test-db') },
  testLLM() { return http.post('/api/admin/config/test-llm') },
  testEmbedding() { return http.post('/api/admin/config/test-embedding') },
}

export default http
