<template>
  <div class="chart-view">
    <div v-if="showData" ref="chartRef" class="chart-container"></div>
    <el-table
      v-if="isTable && showData?.data"
      :data="tableData"
      border
      stripe
      size="small"
    >
      <el-table-column
        v-for="col in showData.table_header"
        :key="col"
        :prop="col"
        :label="col"
        min-width="100"
      />
    </el-table>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch, nextTick } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  detail: { type: Object, required: true },
})

const chartRef = ref(null)
let chartInstance = null

const showType = computed(() => props.detail.show_type)
const showData = computed(() => props.detail.show_data)
const isTable = computed(() => showType.value === '1')

const tableData = computed(() => {
  if (!showData.value?.data || !showData.value?.table_header) return []
  return showData.value.data.map(row => {
    const obj = {}
    showData.value.table_header.forEach((h, i) => { obj[h] = row[i] })
    return obj
  })
})

function renderChart() {
  if (isTable.value || !chartRef.value || !showData.value) return

  if (!chartInstance) {
    chartInstance = echarts.init(chartRef.value)
  }

  const sd = showData.value
  let option = {}

  if (showType.value === '2') {
    // Line chart
    option = {
      title: { text: sd.title, left: 'center' },
      tooltip: { trigger: 'axis' },
      xAxis: { type: 'category', data: sd.x?.split(';') || [] },
      yAxis: { type: 'value' },
      series: [{ type: 'line', data: sd.data?.split(';').map(Number) || [] }],
    }
  } else if (showType.value === '3') {
    // Pie chart
    const names = sd.x?.split(';') || []
    const values = sd.data?.split(';').map(Number) || []
    option = {
      title: { text: sd.title, left: 'center' },
      tooltip: { trigger: 'item' },
      series: [{
        type: 'pie',
        radius: '50%',
        data: names.map((n, i) => ({ name: n, value: values[i] || 0 })),
      }],
    }
  } else if (showType.value === '4') {
    // Bar chart
    option = {
      title: { text: sd.title, left: 'center' },
      tooltip: { trigger: 'axis' },
      xAxis: { type: 'category', data: sd.x?.split(';') || [] },
      yAxis: { type: 'value' },
      series: [{ type: 'bar', data: sd.data?.split(';').map(Number) || [] }],
    }
  }

  chartInstance.setOption(option)
}

onMounted(() => { nextTick(renderChart) })
watch(() => props.detail, () => nextTick(renderChart), { deep: true })
</script>

<style scoped>
.chart-container {
  width: 100%;
  height: 350px;
}
</style>
