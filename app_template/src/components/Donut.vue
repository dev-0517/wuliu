<script setup>
import { computed } from 'vue'
const p = defineProps({ items: { type: Array, default: () => [] }, small: { type: Boolean, default: false } })
const C = ['#2563eb', '#0d9488', '#c2800b', '#7c3aed', '#059669', '#dc2626', '#0284c7']
const segs = computed(() => {
  const total = p.items.reduce((s, x) => s + Number(x.value || 0), 0) || 1
  let acc = 0
  return p.items.map((x, i) => {
    const pct = Number(x.value || 0) / total * 100
    const seg = { label: x.label, value: x.value, pct, offset: -acc, color: C[i % C.length] }
    acc += pct
    return seg
  })
})
const total = computed(() => p.items.reduce((s, x) => s + Number(x.value || 0), 0))
</script>

<template>
  <div class="donut-wrap" :class="{ small }">
    <div class="ring">
      <svg viewBox="0 0 42 42">
        <circle cx="21" cy="21" r="15.9155" fill="none" stroke="#eef2f7" stroke-width="7" />
        <circle v-for="(s, i) in segs" :key="i" cx="21" cy="21" r="15.9155" fill="none"
                :stroke="s.color" stroke-width="7" :stroke-dasharray="`${s.pct} ${100 - s.pct}`"
                :stroke-dashoffset="s.offset" />
      </svg>
      <div class="center"><b>{{ total }}</b><small>合计</small></div>
    </div>
    <ul class="legend">
      <li v-for="(s, i) in segs" :key="i">
        <i :style="{ background: s.color }"></i><span>{{ s.label }}</span><b>{{ s.value }} · {{ s.pct.toFixed(1) }}%</b>
      </li>
      <li v-if="!segs.length" class="muted">暂无数据</li>
    </ul>
  </div>
</template>

<style scoped>
.donut-wrap { display: flex; align-items: center; gap: 18px; min-height: 140px; }
.donut-wrap.small .ring { width: 120px; height: 120px; }
.ring { position: relative; width: 150px; height: 150px; flex-shrink: 0; }
.ring svg { width: 100%; height: 100%; transform: rotate(-90deg); }
.center { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; }
.center b { font-size: 22px; } .center small { color: var(--muted); font-size: 11px; }
.legend { list-style: none; padding: 0; margin: 0; flex: 1; min-width: 0; }
.legend li { display: flex; align-items: center; gap: 7px; font-size: 12px; padding: 3px 0; }
.legend i { width: 9px; height: 9px; border-radius: 2px; flex-shrink: 0; }
.legend span { flex: 1; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.legend b { font-size: 12px; }
</style>
