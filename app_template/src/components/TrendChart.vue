<script setup>
import { computed } from 'vue'
const p = defineProps({ trend: { type: Object, required: true } })
function pts(values, w = 320, h = 100) {
  const max = Math.max(...values, 1)
  return values.map((v, i) =>
    `${(i / (values.length - 1 || 1) * w).toFixed(1)},${(h - v / max * (h - 8)).toFixed(1)}`).join(' ')
}
const orderPts = computed(() => pts(p.trend.orders || []))
const amountPts = computed(() => pts(p.trend.amounts || []))
const maxOrder = computed(() => Math.max(...(p.trend.orders || []), 0))
const maxAmount = computed(() => Math.max(...(p.trend.amounts || []), 0).toFixed(1))
</script>

<template>
  <div class="trend">
    <svg viewBox="0 0 320 100" preserveAspectRatio="none" class="chart">
      <line v-for="i in 4" :key="i" x1="0" :y1="i * 25" x2="320" :y2="i * 25" stroke="#eef2f7" />
      <polyline :points="orderPts" fill="none" stroke="#2563eb" stroke-width="2.2" stroke-linejoin="round" />
      <polyline :points="amountPts" fill="none" stroke="#c2800b" stroke-width="2.2" stroke-linejoin="round" stroke-dasharray="4 3" />
      <circle v-for="(v, i) in (p.trend.orders || [])" :key="'o' + i"
              :cx="i / ((p.trend.orders || []).length - 1 || 1) * 320"
              :cy="100 - v / Math.max(...(p.trend.orders || []), 1) * 92" r="2.3" fill="#2563eb" />
    </svg>
    <div class="legend">
      <span><i class="dot blue"></i>运单（峰值 {{ maxOrder }}）</span>
      <span><i class="dot gold"></i>收款（峰值 ¥{{ maxAmount }}）</span>
    </div>
    <div class="axis">
      <span v-for="(l, i) in p.trend.labels" :key="i" v-show="i % Math.ceil(p.trend.labels.length / 7) === 0">{{ l }}</span>
    </div>
  </div>
</template>

<style scoped>
.chart { width: 100%; height: 130px; display: block; }
.legend { display: flex; gap: 16px; font-size: 12px; color: var(--muted); margin-top: 6px; }
.dot { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 4px; }
.blue { background: #2563eb; } .gold { background: #c2800b; }
.axis { display: flex; justify-content: space-between; font-size: 11px; color: #9ca3af; margin-top: 4px; }
</style>
