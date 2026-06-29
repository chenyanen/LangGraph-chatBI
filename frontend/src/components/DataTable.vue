<template>
  <div class="data-table">
    <el-table
      :data="rows"
      border
      stripe
      size="small"
      max-height="400"
      style="width: 100%"
    >
      <el-table-column
        v-for="h in headers"
        :key="h"
        :prop="h"
        :label="h"
        min-width="120"
        show-overflow-tooltip
      />
    </el-table>
    <div v-if="rows?.length > 10" class="row-count">
      共 {{ rows.length }} 条数据
    </div>
  </div>
</template>

<script setup>
defineProps({
  headers: { type: Array, default: () => [] },
  rows: { type: Array, default: () => [] },
})
</script>

<style scoped>
.data-table { margin-top: 12px; }
.row-count {
  text-align: right;
  font-size: 12px;
  color: #909399;
  margin-top: 4px;
}
</style>
