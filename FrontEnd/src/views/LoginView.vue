<template>
  <el-card class="login-card">
    <el-tabs v-model="activeTab" stretch>
      <el-tab-pane label="登入" name="login">
        <el-form :model="loginForm" label-position="top" @submit.prevent="handleLogin">
          <el-form-item label="使用者帳號 (user_id)">
            <el-input v-model="loginForm.user_id" placeholder="2~50 字元" />
          </el-form-item>
          <el-form-item label="密碼">
            <el-input v-model="loginForm.password" type="password" show-password placeholder="至少 6 碼" />
          </el-form-item>
          <el-button type="primary" native-type="submit" style="width: 100%">登入</el-button>
        </el-form>
      </el-tab-pane>

      <el-tab-pane label="註冊" name="register">
        <el-form :model="regForm" label-position="top" @submit.prevent="handleRegister">
          <el-form-item label="使用者帳號 (user_id)">
            <el-input v-model="regForm.user_id" placeholder="2~50 字元" />
          </el-form-item>
          <el-form-item label="密碼">
            <el-input v-model="regForm.password" type="password" show-password placeholder="至少 6 碼" />
          </el-form-item>
          <el-form-item label="綁定信箱 (選填)">
            <el-input v-model="regForm.bind_email" placeholder="example@mail.com" />
          </el-form-item>
          <el-form-item label="註冊身分">
            <el-radio-group v-model="regForm.role">
              <el-radio value="normal_user">一般顧客</el-radio>
              <el-radio value="store_owner">飲料店店主</el-radio>
            </el-radio-group>
          </el-form-item>
          <el-button type="success" native-type="submit" style="width: 100%">註冊帳號</el-button>
        </el-form>
      </el-tab-pane>
    </el-tabs>
  </el-card>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '../stores/user'
import { ElMessage } from 'element-plus'
import request from '../api/request'

const activeTab = ref('login')
const loginForm = ref({ user_id: '', password: '' })
const regForm = ref({ user_id: '', password: '', bind_email: '', role: 'normal_user' })

const userStore = useUserStore()
const router = useRouter()

const handleLogin = async () => {
  try {
    // 後端 TokenResponse 回傳: { access_token, token_type, user_id, role }
    const res = await request.post('/auth/login', loginForm.value)
    userStore.setAuth(res.access_token, { user_id: res.user_id, role: res.role })
    ElMessage.success('登入成功！')
    router.push('/')
  } catch {
    // 錯誤已由攔截器提示
  }
}

const handleRegister = async () => {
  try {
    const payload = { ...regForm.value, bind_email: regForm.value.bind_email || null }
    await request.post('/auth/register', payload)
    ElMessage.success('註冊成功，請登入！')
    activeTab.value = 'login'
    loginForm.value.user_id = regForm.value.user_id
  } catch {
    // 錯誤已由攔截器提示
  }
}
</script>

<style scoped>
.login-card {
  max-width: 420px;
  margin: 40px auto;
}
</style>