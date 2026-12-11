<script setup>
import { useRouter } from 'vue-router'
defineProps({
  items: { type: Array, required: true },
  active: { type: String, default: '' },
  tone: { type: String, default: 'light' },  // light=渐变头内白字 / solid=白底页面深色字
})
const router = useRouter()
</script>

<template>
  <div class="switchbar" :class="'tone-' + tone">
    <button v-for="it in items" :key="it.path" :class="{ on: active === it.path }"
            @click="router.push(it.path)">
      <span v-if="it.ico" class="sb-ico">{{ it.ico }}</span>{{ it.label }}
    </button>
  </div>
</template>

<style scoped>
.switchbar {
  display: flex; gap: 4px; padding: 3px;
  background: rgba(255, 255, 255, .18);
  border: 1px solid rgba(255, 255, 255, .32);
  border-radius: 10px; margin-top: 12px;
}
.switchbar button {
  flex: 1; display: flex; align-items: center; justify-content: center; gap: 5px;
  border: none; border-radius: 7px; padding: 7px 8px;
  background: transparent; color: rgba(255, 255, 255, .88);
  font-size: 12px; white-space: nowrap; cursor: pointer;
}
.switchbar button.on { background: #fff; color: #1d4ed8; font-weight: 700; box-shadow: 0 1px 4px rgba(0, 0, 0, .1); }
.sb-ico { font-size: 13px; }
/* 白底页面：容器浅灰、文字深灰，选中项蓝底白字 */
.switchbar.tone-solid { background: #eef1f6; border-color: #e2e6ee; }
.switchbar.tone-solid button { color: #64748b; }
.switchbar.tone-solid button.on { background: #2563eb; color: #fff; }
</style>
