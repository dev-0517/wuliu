import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/login', name: 'login', component: () => import('./views/LoginView.vue'), meta: { public: true } },
  { path: '/', name: 'dashboard', component: () => import('./views/DashboardView.vue'), meta: { title: '运营总览' } },
  { path: '/analytics', name: 'analytics', component: () => import('./views/AnalyticsView.vue'), meta: { title: '数据分析' } },
  { path: '/orders', name: 'orders', component: () => import('./views/OrdersView.vue'), meta: { title: '运单管理' } },
  { path: '/orders/new', name: 'order-new', component: () => import('./views/OrderFormView.vue'), meta: { title: '新建运单' } },
  { path: '/orders/:id', name: 'order-detail', component: () => import('./views/OrderDetailView.vue'), meta: { title: '运单详情' } },
  { path: '/vehicles', name: 'vehicles', component: () => import('./views/VehiclesView.vue'), meta: { title: '车辆管理' } },
  { path: '/vehicles/:id', name: 'vehicle-detail', component: () => import('./views/VehicleDetailView.vue'), meta: { title: '车辆详情' } },
  { path: '/drivers', name: 'drivers', component: () => import('./views/DriversView.vue'), meta: { title: '司机管理' } },
  { path: '/drivers/:id', name: 'driver-detail', component: () => import('./views/DriverDetailView.vue'), meta: { title: '司机详情' } },
  { path: '/branches', name: 'branches', component: () => import('./views/BranchesView.vue'), meta: { title: '网点管理' } },
  { path: '/branches/:id', name: 'branch-detail', component: () => import('./views/BranchDetailView.vue'), meta: { title: '网点详情' } },
  { path: '/payments', name: 'payments', component: () => import('./views/PaymentsView.vue'), meta: { title: '支付审核' } },
  { path: '/products', name: 'products', component: () => import('./views/ProductsView.vue'), meta: { title: '商品管理' } },
  { path: '/location', name: 'location', component: () => import('./views/LocationView.vue'), meta: { title: '定位系统' } },
  { path: '/users', name: 'users', component: () => import('./views/UsersView.vue'), meta: { title: '用户管理' } },
  { path: '/ai-manage', name: 'ai-manage', component: () => import('./views/AiManageView.vue'), meta: { title: '客服监控' } },
  { path: '/monitor', name: 'monitor', component: () => import('./views/MonitorView.vue'), meta: { title: '运营监控' } },
  { path: '/after-sales', name: 'after-sales', component: () => import('./views/AfterSalesView.vue'), meta: { title: '售后处理' } },
  { path: '/settlements', name: 'settlements', component: () => import('./views/SettlementsView.vue'), meta: { title: '担保结算' } }
]

const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach((to) => {
  const token = localStorage.getItem('token')
  if (!to.meta.public && !token) return { name: 'login' }
  if (to.name === 'login' && token) return { name: 'dashboard' }
  document.title = to.meta.title ? `${to.meta.title} · 物流管理系统` : '物流管理系统'
  return true
})

export default router
