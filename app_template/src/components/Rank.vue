<script setup>
import { computed } from 'vue'
const p = defineProps({
  items: { type: Array, default: () => [] },
  valueKey: { type: String, default: 'value' },
})
const max = computed(() => Math.max(...p.items.map(x => Number(x[p.valueKey] || 0)), 1))
</script>

<template>
  <div class="ranks">
    <div v-for="(x, i) in p.items" :key="i" class="row">
      <span class="name">{{ x.label || x.name }}</span>
      <div class="track"><i :style="{ width: Number(x[p.valueKey] || 0) / max * 100 + '%' }"></i></div>
      <b>{{ x[p.valueKey] }}</b>
    </div>
    <div v-if="!p.items.length" class="muted">暂无数据</div>
  </div>
</template>

<style scoped>
.ranks { display: flex; flex-direction: column; gap: 7px; min-height: 120px; }
.row { display: flex; align-items: center; gap: 10px; font-size: 13px; }
.name { width: 120px; flex-shrink: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: #374151; }
.track { flex: 1; height: 9px; background: #eef2f7; border-radius: 5px; overflow: hidden; }
.track i { display: block; height: 100%; background: linear-gradient(90deg, #93c5fd, #2563eb); border-radius: 5px; }
.row b { width: 50px; text-align: right; font-size: 12px; }
</style>
