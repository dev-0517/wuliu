<script setup>
const p = defineProps({ rows: { type: Array, default: () => [] } })
</script>

<template>
  <div class="scroll">
    <table class="t">
      <thead><tr><th>单号</th><th>商品</th><th>状态</th><th>重量</th><th>收货地</th><th>日期</th></tr></thead>
      <tbody>
        <tr v-for="(r, i) in p.rows" :key="i">
          <td class="mono">{{ r.no }}</td>
          <td>{{ r.goods }}</td>
          <td><span class="badge">{{ r.status }}</span></td>
          <td>{{ r.kg }}kg</td>
          <td class="addr">{{ r.to }}</td>
          <td>{{ r.time }}</td>
        </tr>
        <tr v-if="!p.rows.length"><td colspan="6" class="muted">暂无运单</td></tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.scroll { overflow-x: auto; }
.t { width: 100%; border-collapse: collapse; font-size: 12px; white-space: nowrap; }
.t th { text-align: left; color: var(--muted); font-weight: 500; padding: 7px 8px; border-bottom: 1px solid var(--line); }
.t td { padding: 7px 8px; border-bottom: 1px solid #f3f4f6; }
.mono { font-family: ui-monospace, monospace; color: #374151; }
.addr { max-width: 240px; overflow: hidden; text-overflow: ellipsis; }
.badge { background: var(--accent-soft); color: var(--accent); padding: 2px 8px; border-radius: 999px; font-size: 11px; }
</style>
