<template>
  <el-card shadow="never">
    <template #header>
      <div style="display: flex; justify-content: space-between; align-items: center">
        <span style="font-weight: bold; font-size: 16px">📝 我的評論歷史</span>
        <el-tag type="warning" effect="plain">共 {{ historyList.length }} 筆評論紀錄</el-tag>
      </div>
    </template>

    <el-table v-if="historyList.length" :data="historyList" border stripe>
      <el-table-column label="店家名稱" min-width="190">
        <template #default="{ row }">
          <el-link type="primary" @click="$router.push(`/stores/${row.store_id}`)">
            {{ row.store_name || `店家 #${row.store_id}` }}
          </el-link>
        </template>
      </el-table-column>

      <el-table-column prop="product_name" label="評論飲品" min-width="150" />

      <el-table-column label="評分" width="120">
        <template #default="{ row }">
          <el-tag size="small" type="warning" effect="plain">⭐ {{ row.score }} / 10</el-tag>
        </template>
      </el-table-column>

      <el-table-column label="評論內容" min-width="240">
        <template #default="{ row }">
          <span>{{ row.comment || '（僅評分，無文字評論）' }}</span>
          <span v-if="row.is_edited" class="edited-badge"> (已編輯)</span>
        </template>
      </el-table-column>

      <el-table-column label="時間" width="150">
        <template #default="{ row }">
          <span class="time-text">{{ row.updated_at || row.created_at || '-' }}</span>
        </template>
      </el-table-column>

      <el-table-column label="操作" width="120">
        <template #default="{ row }">
          <el-button size="small" type="primary" plain @click="$router.push(`/stores/${row.store_id}`)">
            查看店家
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-empty v-else description="你還沒有留過任何評論，快去店家菜單分享你的口味吧！">
      <el-button type="primary" @click="$router.push('/')">去探索飲料店</el-button>
    </el-empty>
  </el-card>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useUserStore } from '../stores/user'

const userStore = useUserStore()
const historyList = ref([])

onMounted(() => {
  const uid = String(userStore.userInfo?.user_id || userStore.userId || '').trim()
  if (!uid) {
    historyList.value = []
    return
  }
  try {
    const raw = JSON.parse(localStorage.getItem(`sugardrink_review_history_${uid}`) || '[]')
    historyList.value = Array.isArray(raw) ? raw : []
  } catch {
    historyList.value = []
  }
})
</script>

<style scoped>
.edited-badge {
  font-size: 12px;
  color: #9ca3af;
  font-style: italic;
}
.time-text {
  font-size: 12px;
  color: #9ca3af;
}
</style>