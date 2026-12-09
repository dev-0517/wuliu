<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

const route = useRoute()
const router = useRouter()

const isPublic = computed(() => route.meta.public)

// 每个模块一个低饱和主题色，只用于标题条、选中态和描边
const themes = {
  dashboard: ['#2563eb', '#eaf1ff', '#f8faff'],
  orders: ['#2563eb', '#eaf1ff', '#f8faff'],
  payments: ['#c2800b', '#fbf0d9', '#fffcf5'],
  vehicles: ['#0d9488', '#d9f1ed', '#f5fbfa'],
  drivers: ['#7c3aed', '#ece7fd', '#faf8ff'],
  branches: ['#059669', '#d8f2e5', '#f5fbf8'],
  products: ['#c2800b', '#fbf0d9', '#fffcf5'],
  location: ['#0284c7', '#d9effb', '#f5fbff'],
  users: ['#7c3aed', '#ece7fd', '#faf8ff']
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

const menus = [
  { name: 'dashboard', label: '运营总览', path: '/', icon: '▦' },
  { name: 'orders', label: '运单管理', path: '/orders', icon: '▤' },
  { name: 'payments', label: '支付审核', path: '/payments', icon: '¥' },
  { name: 'vehicles', label: '车辆管理', path: '/vehicles', icon: '▭' },
  { name: 'drivers', label: '司机管理', path: '/drivers', icon: '☻' },
  { name: 'branches', label: '网点管理', path: '/branches', icon: '⌂' },
  { name: 'products', label: '商品管理', path: '/products', icon: '◈' },
  { name: 'location', label: '定位系统', path: '/location', icon: '◎' },
  { name: 'users', label: '用户管理', path: '/users', icon: '♙' }
]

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
        <router-link
          v-for="m in menus"
          :key="m.name"
          :to="m.path"
          :class="{ active: route.name === m.name || (m.name === 'orders' && route.name === 'order-detail') }"
        >
          <span class="ico">{{ m.icon }}</span>{{ m.label }}
        </router-link>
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

    <!-- 手机端底部导航 -->
    <nav class="tabbar">
      <router-link
        v-for="m in menus"
        :key="m.name"
        :to="m.path"
        :class="{ active: route.name === m.name || (m.name === 'orders' && route.name === 'order-detail') }"
      >
        {{ m.label }}
      </router-link>
    </nav>
  </div>
</template>
