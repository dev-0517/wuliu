import { createApp } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import App from './App.vue'
import AiAssistant from './pages/AiAssistant.vue'
import Analysis from './pages/Analysis.vue'
import Branches from './pages/Branches.vue'
import Chat from './pages/Chat.vue'
import Home from './pages/Home.vue'
import Login from './pages/Login.vue'
import Location from './pages/Location.vue'
import Mall from './pages/Mall.vue'
import Me from './pages/Me.vue'
import MyOrders from './pages/MyOrders.vue'
import OrderDetail from './pages/OrderDetail.vue'
import OrderMap from './pages/OrderMap.vue'
import ScanConfirm from './pages/ScanConfirm.vue'
import ScanSend from './pages/ScanSend.vue'
import Notifications from './pages/Notifications.vue'
import Points from './pages/Points.vue'
import Cart from './pages/Cart.vue'
import AddressBook from './pages/AddressBook.vue'
import AfterSale from './pages/AfterSale.vue'
import Benefits from './pages/Benefits.vue'
import Track from './pages/Track.vue'
import Member from './pages/Member.vue'
import './style.css'

const router = createRouter({
  history: createWebHashHistory('/app/'),
  routes: [
    { path: '/login', component: Login },
    { path: '/scan-confirm', component: ScanConfirm },
    { path: '/scan-send', component: ScanSend },
    { path: '/', component: Home },
    { path: '/order/:id', component: OrderDetail },
    { path: '/order/:id/map', component: OrderMap },
    { path: '/my-orders', component: MyOrders },
    { path: '/branches', component: Branches },
    { path: '/mall', component: Mall },
    { path: '/chat', component: Chat },
    { path: '/chat/:peerId', component: Chat },
    { path: '/ai', component: AiAssistant },
    { path: '/analytics', component: Analysis },
    { path: '/location', component: Location },
    { path: '/me', component: Me },
    { path: '/notifications', component: Notifications },
    { path: '/points', component: Points },
    { path: '/cart', component: Cart },
    { path: '/address-book', component: AddressBook },
    { path: '/after-sale', component: AfterSale },
    { path: '/benefits', component: Benefits },
    { path: '/track', component: Track },
    { path: '/member', component: Member },
  ],
})

// 未登录跳登录页（login / 扫码确认页除外，确认页内部自行处理登录引导）
router.beforeEach((to) => {
  if (!['/login', '/scan-confirm'].includes(to.path) && !localStorage.getItem('app_token')) {
    return '/login'
  }
})

createApp(App).use(router).mount('#app')
