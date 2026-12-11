<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

const route = useRoute()
const router = useRouter()

const isPublic = computed(() => route.meta.public)

// 每个模块一个低饱和主题色，只用于标题条、选中态和描边
const themes = {
  dashboard: ['#2563eb', '#eaf1ff', '#f8faff'],
  analytics: ['#0d9488', '#d9f1ed', '#f5fbfa'],
  orders: ['#2563eb', '#eaf1ff', '#f8faff'],
  payments: ['#c2800b', '#fbf0d9', '#fffcf5'],
  vehicles: ['#0d9488', '#d9f1ed', '#f5fbfa'],
  drivers: ['#7c3aed', '#ece7fd', '#faf8ff'],
  branches: ['#059669', '#d8f2e5', '#f5fbf8'],
  products: ['#c2800b', '#fbf0d9', '#fffcf5'],
  location: ['#0284c7', '#d9effb', '#f5fbff'],
  users: ['#7c3aed', '#ece7fd', '#faf8ff'],
  'ai-manage': ['#6366f1', '#eef2ff', '#f8f9ff'],
  monitor: ['#0e7490', '#e0f2fe', '#f5fbff'],
  'after-sales': ['#be123c', '#ffe4e6', '#fff8f9'],
  settlements: ['#047857', '#d1fae5', '#f6fefb']
}
const theme = computed(() => {
  const key = String(route.name || '').replace(/-(new|detail)$/, '')
  return themes[key] || themes.dashboard
})

const user = computed(() => {
  try {
    return JSON.parse(localStorage.getItem('user') || 'null')
  } catch {
    return null
  }
})

const items = {
  dashboard: { name: 'dashboard', label: '运营总览', path: '/', icon: '▦' },
  analytics: { name: 'analytics', label: '数据分析', short: '分析', path: '/analytics', icon: '◔' },
  orders: { name: 'orders', label: '运单管理', path: '/orders', icon: '▤' },
  payments: { name: 'payments', label: '支付审核', path: '/payments', icon: '¥' },
  vehicles: { name: 'vehicles', label: '车辆管理', path: '/vehicles', icon: '▭' },
  drivers: { name: 'drivers', label: '司机管理', path: '/drivers', icon: '☻' },
  branches: { name: 'branches', label: '网点管理', path: '/branches', icon: '⌂' },
  products: { name: 'products', label: '商品管理', path: '/products', icon: '◈' },
  location: { name: 'location', label: '定位系统', path: '/location', icon: '◎' },
  users: { name: 'users', label: '用户管理', path: '/users', icon: '♙' },
  aiManage: { name: 'ai-manage', label: '客服监控', short: '客服', path: '/ai-manage', icon: '✦' },
  monitor: { name: 'monitor', label: '运营监控', short: '监控', path: '/monitor', icon: '◉' },
  afterSales: { name: 'after-sales', label: '售后处理', short: '售后', path: '/after-sales', icon: '↩' },
  settlements: { name: 'settlements', label: '担保结算', short: '结算', path: '/settlements', icon: '¥' }
}

// 侧栏菜单：三个两两合并的分组 + 三个独立入口
const menus = [
  items.dashboard,
  items.analytics,
  items.orders,
  { label: '司机车辆', icon: '☻', children: [items.drivers, items.vehicles] },
  { label: '商品支付', icon: '◈', children: [items.products, items.payments, items.settlements] },
  { label: '网点定位', icon: '⌂', children: [items.branches, items.location] },
  items.users,
  items.afterSales,
  items.aiManage,
  items.monitor
]

const openGroups = ref({})
function groupActive(group) {
  return group.children.some(c => route.name === c.name)
}
watch(() => route.name, () => {
  menus.forEach(m => {
    if (m.children && groupActive(m)) openGroups.value[m.label] = true
  })
}, { immediate: true })

function toggleGroup(group) {
  const next = !openGroups.value[group.label]
  openGroups.value[group.label] = next
  if (next && !groupActive(group)) router.push(group.children[0].path)
}

function isActive(m) {
  return route.name === m.name || (m.name === 'orders' && route.name === 'order-detail')
}

function tabClick(m) {
  if (!m.children) {
    router.push(m.path)
    return
  }
  const idx = m.children.findIndex(c => route.name === c.name)
  router.push(m.children[(idx + 1) % m.children.length].path)
}

function logout() {
  localStorage.removeItem('token')
  localStorage.removeItem('user')
  router.push('/login')
}
</script>

<template>
  <router-view v-if="isPublic" />

  <div v-else class="layout" :style="{
    '--accent': theme[0],
    '--accent-soft': theme[1],
    '--accent-tint': theme[2]
  }">
    <aside class="sidebar">
      <h1>物流管理系统</h1>
      <nav>
        <template v-for="m in menus" :key="m.label || m.name">
          <router-link
            v-if="!m.children"
            :to="m.path"
            :class="{ active: isActive(m) }"
          >
            <span class="ico">{{ m.icon }}</span>{{ m.label }}
          </router-link>
          <template v-else>
            <button class="group-btn" :class="{ active: groupActive(m) }" @click="toggleGroup(m)">
              <span class="ico">{{ m.icon }}</span>{{ m.label }}
              <span class="arrow">{{ openGroups[m.label] ? '⌄' : '›' }}</span>
            </button>
            <div v-if="openGroups[m.label]" class="submenu">
              <router-link
                v-for="c in m.children"
                :key="c.name"
                :to="c.path"
                :class="{ active: isActive(c) }"
              >
                <span class="ico">{{ c.icon }}</span>{{ c.label }}
              </router-link>
            </div>
          </template>
        </template>
      </nav>
    </aside>

    <div class="main">
      <header class="topbar">
        <h2>{{ route.meta.title || '物流管理系统' }}</h2>
        <div class="who">
          <span class="who-name">{{ user?.username }}（{{ user?.role === 'admin' ? '管理员' : '操作员' }}）</span>
          <button class="link" @click="logout">退出</button>
        </div>
      </header>
      <main class="content">
        <router-view />
      </main>
    </div>

    <!-- 手机端底部导航：重复点击分组可在组内切换 -->
    <nav class="tabbar">
      <a
        v-for="m in menus"
        :key="m.label || m.name"
        href="javascript:void(0)"
        :class="{ active: m.children ? groupActive(m) : isActive(m) }"
        @click="tabClick(m)"
      >
        {{ m.short || m.label }}
      </a>
    </nav>
  </div>
</template>
