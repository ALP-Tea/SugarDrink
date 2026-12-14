<template>
  <el-card shadow="never">
    <template #header>
      <div style="display: flex; justify-content: space-between; align-items: center">
        <span style="font-weight: bold; font-size: 16px">❤️ 我的最愛飲品清單</span>
        <el-tag type="danger" effect="plain">共 {{ favorites.length }} 項收藏</el-tag>
      </div>
    </template>

    <el-table v-if="favorites.length" :data="favorites" border stripe>
      <el-table-column label="店家名稱" min-width="200">
        <template #default="{ row }">
          <el-link type="primary" @click="$router.push(`/stores/${row.store_id}`)">
            {{ row.brand_name ? `${row.brand_name} - ${row.store_name}` : (row.store_name || `店家 #${row.store_id}`) }}
          </el-link>
        </template>
      </el-table-column>
      <el-table-column prop="product_name" label="飲品名稱" min-width="160" />
      <el-table-column label="價格 (NT$)" width="130">
        <template #default="{ row }">
          <span v-if="row.sell_price !== undefined">${{ row.sell_price }}</span>
          <span v-else>-</span>
          <el-tag v-if="row.is_available === false" size="small" type="info" style="margin-left: 6px">
            已下架
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="220">
        <template #default="{ row }">
          <el-button size="small" type="primary" plain @click="$router.push(`/stores/${row.store_id}`)">
            前往店家
          </el-button>
          <el-button size="small" type="danger" plain @click="removeFavorite(row)">
            取消收藏
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-empty v-else description="目前還沒有收藏任何飲品，快去店家菜單點擊愛心收藏吧！">
      <el-button type="primary" @click="$router.push('/')">去探索飲料店</el-button>
    </el-empty>
  </el-card>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import request from '../api/request'

const favorites = ref([])

const fetchFavorites = async () => {
  try {
    const res = await request.get('/favorites')
    favorites.value = Array.isArray(res) ? res : (res?.favorites || res?.items || [])
  } catch {
    favorites.value = []
  }
}

const removeFavorite = async (row) => {
  try {
    await request.post(`/favorites/${row.store_id}/${row.product_id}`)
    ElMessage.success('已從最愛移除')
    await fetchFavorites()
  } catch {
    // 錯誤由攔截器提示
  }
}

onMounted(fetchFavorites)
</script>