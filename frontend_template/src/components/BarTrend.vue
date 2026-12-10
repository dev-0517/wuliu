<script setup>
import { computed } from 'vue'
const p = defineProps({ labels: { type: Array, default: () => [] }, values: { type: Array, default: () => [] }, unit: { type: String, default: '' } })
const max = computed(() => Math.max(...p.values, 1))
</script>

<template>
  <div class="bars">
    <div v-for="(v, i) in p.values" :key="i" class="col" :title="`${p.labels[i]}：${v}${p.unit}`">
      <div class="bar-wrap"><i :style="{ height: Math.max(v / max * 100, v ? 3 : 0) + '%' }"></i></div>
      <span class="lab">{{ p.labels[i] }}</span>
    </div>
  </div>
</template>

<style scoped>
.bars { display: flex; align-items: flex-end; gap: 3px; height: 150px; overflow-x: auto; padding-top: 8px; }
.col { flex: 1 0 18px; min-width: 18px; text-align: center; height: 100%; display: flex; flex-direction: column; }
.bar-wrap { flex: 1; display: flex; align-items: flex-end; justify-content: center; }
.bar-wrap i { width: 70%; max-width: 26px; background: linear-gradient(180deg, #3b82f6, #93c5fd); border-radius: 4px 4px 0 0; display: block; }
.lab { font-size: 10px; color: #9ca3af; margin-top: 5px; white-space: nowrap; }
</style>
