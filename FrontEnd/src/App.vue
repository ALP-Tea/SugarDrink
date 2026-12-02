<template>
  <el-container class="layout-container">
    <el-header class="navbar">
      <div class="logo" @click="$router.push('/')">🧋 小糖水 SugarDrink</div>
      <div class="nav-links">
        <el-button text @click="$router.push('/')">首頁探索</el-button>
        <el-button
          v-if="userStore.isLoggedIn"
          type="danger"
          plain
          @click="$router.push('/favorites')"
        >
          ❤️ 我的最愛
        </el-button>
                <el-button
          v-if="userStore.isLoggedIn"
          plain
          @click="$router.push('/history')"
        >
        📝 評論歷史
        </el-button>
        <el-button
          v-if="userStore.role === 'store_owner'"
          type="warning"
          plain
          @click="$router.push('/owner')"
        >

          🏪 店長菜單管理
        </el-button>

        <template v-if="userStore.isLoggedIn">
          <el-tag size="small" :type="userStore.role === 'store_owner' ? 'warning' : 'info'">
            {{ userStore.userInfo?.user_id || userStore.userId }}（{{ userStore.role === 'store_owner' ? '店長' : '一般會員' }}）
          </el-tag>
          <el-button size="small" @click="handleLogout">登出</el-button>
        </template>
        <el-button v-else type="primary" @click="$router.push('/login')">登入 / 註冊</el-button>
      </div>
    </el-header>

    <el-main class="main-content">
      <router-view />
    </el-main>
  </el-container>
</template>

<script setup>
import { useUserStore } from './stores/user'
import { useRouter } from 'vue-router'

const userStore = useUserStore()
const router = useRouter()

const handleLogout = () => {
  userStore.logout()
  router.push('/login')
}
</script>

<style>
body {
  margin: 0;
  font-family: 'PingFang TC', 'Microsoft JhengHei', sans-serif;
  background-color: #f7f8fa;
}
.navbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  background: #fff;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
  padding: 0 24px;
}
.logo {
  font-size: 20px;
  font-weight: bold;
  cursor: pointer;
  color: #d97706;
}
.nav-links {
  display: flex;
  align-items: center;
  gap: 12px;
}
.main-content {
  max-width: 1100px;
  width: 100%;
  margin: 0 auto;
  padding: 24px;
}
</style>