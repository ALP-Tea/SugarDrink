import { createRouter, createWebHistory } from 'vue-router'
import { useUserStore } from '../stores/user'
import { ElMessage } from 'element-plus'

const routes = [
  {
    path: '/',
    name: 'Home',
    component: () => import('../views/HomeView.vue')
  },
  {
    path: '/stores/:id',
    name: 'StoreDetail',
    component: () => import('../views/StoreDetailView.vue')
  },
  {
    path: '/login',
    name: 'Login',
    component: () => import('../views/LoginView.vue')
  },
  {
    path: '/favorites',
    name: 'Favorites',
    component: () => import('../views/FavoritesView.vue'),
    meta: { requiresAuth: true }
  },
  {
    path: '/owner',
    name: 'OwnerDashboard',
    component: () => import('../views/OwnerDashboard.vue'),
    meta: { roles: ['store_owner'] }
  },
  {
  path: '/history',
  name: 'ReviewHistory',
  component: () => import('../views/ReviewHistoryView.vue'),
  meta: { requiresAuth: true }
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach((to, from, next) => {
  const userStore = useUserStore()

  if (to.meta.requiresAuth && !userStore.isLoggedIn) {
    ElMessage.warning('請先登入帳號後再查看我的最愛')
    return next('/login')
  }

  if (to.meta.roles && !to.meta.roles.includes(userStore.role)) {
    ElMessage.warning('您沒有權限進入此頁面，請先登入店長帳號')
    return next('/login')
  }

  next()
})

export default router