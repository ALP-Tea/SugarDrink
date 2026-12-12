<template>
  <div>
    <div class="history-top-bar">
      <el-page-header @back="$router.push('/')" content="📝 我的評論歷史" />
      <div class="history-controls">
        <el-checkbox v-model="onlyWithComment" @change="fetchMyReviews">
          僅顯示有文字評論
        </el-checkbox>
        <el-select v-model="sortBy" style="width: 175px">
          <el-option label="最新時間 ↓" value="time_desc" />
          <el-option label="最舊時間 ↑" value="time_asc" />
          <el-option label="評分由高到低 ↓" value="score_desc" />
          <el-option label="評分由低到高 ↑" value="score_asc" />
        </el-select>
        <el-tag type="info" effect="plain">共 {{ sortedReviews.length }} 則</el-tag>
      </div>
    </div>

    <el-skeleton v-if="loading" :rows="5" animated />

    <div v-else-if="pagedReviews.length" class="history-list">
      <el-card
        v-for="item in pagedReviews"
        :key="`${item.store_id}_${item.product_id}`"
        shadow="hover"
        class="history-card"
      >
        <div class="card-header">
          <div class="drink-meta">
            <strong class="drink-title">{{ item.product_name }}</strong>
            <el-tag
              size="small"
              effect="plain"
              class="store-tag"
              @click="$router.push(`/stores/${item.store_id}`)"
            >
              🏪 {{ getStoreLabel(item) }} →
            </el-tag>
            <el-tag size="small" type="warning" effect="plain">
              ⭐ {{ item.score }} / 10 分
            </el-tag>
            <span v-if="item.is_edited" class="edited-badge">(已編輯)</span>
          </div>

          <div class="action-meta">
            <span class="time-text">{{ formatDateTime(item.updated_at) }}</span>
            <el-button size="small" type="primary" link @click="openEditDialog(item)">
              ✏️ 編輯
            </el-button>
            <el-button size="small" type="danger" link @click="deleteReview(item)">
              🗑️ 刪除
            </el-button>
          </div>
        </div>

        <p class="comment-body">
          {{ item.comment && item.comment.trim() ? item.comment : '（僅評分，無文字評論）' }}
        </p>
      </el-card>

      <div v-if="sortedReviews.length > PAGE_SIZE" class="pagination-wrap">
        <el-pagination
          v-model:current-page="currentPage"
          :page-size="PAGE_SIZE"
          :total="sortedReviews.length"
          layout="prev, pager, next"
          background
        />
      </div>
    </div>

    <el-empty
      v-else
      description="目前還沒有任何評論紀錄，快去探索喜歡的飲品並留下評價吧！"
      style="margin-top: 40px"
    >
      <el-button type="primary" @click="$router.push('/')">前往探索店家</el-button>
    </el-empty>

    <el-dialog
      v-model="editDialogVisible"
      :title="`編輯評論：${editingItem?.product_name || ''}`"
      width="520px"
      @closed="resetEditState"
    >
      <el-form :model="editForm" label-width="95px">
        <el-form-item label="店家">
          <span>{{ editingItem ? getStoreLabel(editingItem) : '' }}</span>
        </el-form-item>
        <el-form-item label="評分 (1-10)">
          <div style="display: flex; align-items: center; gap: 14px; width: 100%">
            <el-slider v-model="editForm.score" :min="1" :max="10" :step="1" style="flex: 1" />
            <el-input-number
              v-model="editForm.score"
              :min="1"
              :max="10"
              size="small"
              style="width: 100px"
            />
          </div>
        </el-form-item>
        <el-form-item label="評論內容">
          <el-input
            v-model="editForm.comment"
            type="textarea"
            :rows="3"
            maxlength="500"
            show-word-limit
            placeholder="分享甜度冰塊建議或口感（最多 500 字）..."
          />
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="editDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitEdit">
          儲存修改
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import request from '../api/request'
import { useUserStore } from '../stores/user'

const PAGE_SIZE = 10

const router = useRouter()
const userStore = useUserStore()

const loading = ref(false)
const reviews = ref([])
const storeNameMap = ref({})
const onlyWithComment = ref(false)
const sortBy = ref('time_desc')
const currentPage = ref(1)

const editDialogVisible = ref(false)
const editingItem = ref(null)
const submitting = ref(false)
const editForm = ref({ score: 8, comment: '' })

const parseTimestamp = (raw) => {
  if (!raw) return 0
  const ts = Date.parse(String(raw).replace(/\//g, '-'))
  return Number.isNaN(ts) ? 0 : ts
}

const formatDateTime = (raw) => {
  if (!raw) return ''
  const d = new Date(raw)
  if (Number.isNaN(d.getTime())) return String(raw)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}/${pad(d.getMonth() + 1)}/${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

const getStoreLabel = (item) => {
  const mapped = storeNameMap.value[Number(item.store_id)]
  if (mapped) return mapped
  if (item.brand_name) return `${item.brand_name}（分店 #${item.store_id}）`
  return `分店 #${item.store_id}`
}

const sortedReviews = computed(() => {
  const list = [...reviews.value]
  if (sortBy.value === 'time_desc') {
    list.sort((a, b) => parseTimestamp(b.updated_at) - parseTimestamp(a.updated_at))
  } else if (sortBy.value === 'time_asc') {
    list.sort((a, b) => parseTimestamp(a.updated_at) - parseTimestamp(b.updated_at))
  } else if (sortBy.value === 'score_desc') {
    list.sort(
      (a, b) =>
        (Number(b.score) || 0) - (Number(a.score) || 0) ||
        parseTimestamp(b.updated_at) - parseTimestamp(a.updated_at)
    )
  } else if (sortBy.value === 'score_asc') {
    list.sort(
      (a, b) =>
        (Number(a.score) || 0) - (Number(b.score) || 0) ||
        parseTimestamp(b.updated_at) - parseTimestamp(a.updated_at)
    )
  }
  return list
})

const pagedReviews = computed(() => {
  const start = (currentPage.value - 1) * PAGE_SIZE
  return sortedReviews.value.slice(start, start + PAGE_SIZE)
})

watch([sortBy, onlyWithComment], () => {
  currentPage.value = 1
})

const fetchStoresLookup = async () => {
  try {
    const res = await request.get('/stores/search', { silentError: true })
    const list = Array.isArray(res) ? res : (res?.stores || [])
    const map = {}
    for (const s of list) {
      map[Number(s.store_id)] = `${s.brand_name} - ${s.store_name}`
    }
    storeNameMap.value = map
  } catch {
    storeNameMap.value = {}
  }
}

const fetchMyReviews = async () => {
  if (!userStore.isLoggedIn) {
    ElMessage.warning('請先登入後查看評論歷史')
    return router.push('/login')
  }
  loading.value = true
  try {
    const res = await request.get('/products/me/ratings', {
      params: {
        only_with_comment: onlyWithComment.value,
        limit: 100,
        offset: 0
      }
    })
    reviews.value = Array.isArray(res?.ratings) ? res.ratings : (Array.isArray(res) ? res : [])
  } catch {
    reviews.value = []
  } finally {
    loading.value = false
  }
}

const openEditDialog = (item) => {
  editingItem.value = item
  editForm.value = {
    score: Number(item.score) || 8,
    comment: item.comment || ''
  }
  editDialogVisible.value = true
}

const deleteReview = async (item) => {
  try {
    await ElMessageBox.confirm(
      `確定要刪除「${getStoreLabel(item)} - ${item.product_name}」的這則評論嗎？`,
      '刪除確認',
      {
        confirmButtonText: '確定刪除',
        cancelButtonText: '取消',
        type: 'warning'
      }
    )
  } catch {
    return
  }

  const sid = Number(item.store_id)
  const pid = Number(item.product_id)

  try {
    await request.delete(`/stores/${sid}/products/${pid}/rating`)
    reviews.value = reviews.value.filter(
      (r) => !(Number(r.store_id) === sid && Number(r.product_id) === pid)
    )
    ElMessage.success('評論已刪除！')
  } catch {
    // 錯誤訊息由攔截器統一提示
  }
}

const resetEditState = () => {
  editingItem.value = null
  submitting.value = false
}

const submitEdit = async () => {
  if (!editingItem.value || submitting.value) return
  if (editForm.value.score < 1 || editForm.value.score > 10) {
    return ElMessage.warning('請給予 1 到 10 分的評分')
  }

  submitting.value = true
  const sid = Number(editingItem.value.store_id)
  const pid = Number(editingItem.value.product_id)
  const payload = {
    score: Number(editForm.value.score),
    comment: (editForm.value.comment || '').trim()
  }

  try {
    const res = await request.put(`/stores/${sid}/products/${pid}/rating`, payload)
    const updated = res?.rating || {}
    const idx = reviews.value.findIndex(
      (r) => Number(r.store_id) === sid && Number(r.product_id) === pid
    )
    if (idx !== -1) {
      reviews.value[idx] = {
        ...reviews.value[idx],
        score: payload.score,
        comment: payload.comment,
        is_edited: updated.is_edited ?? true,
        updated_at: updated.updated_at || new Date().toISOString()
      }
    }
    ElMessage.success('評論已更新！')
    editDialogVisible.value = false
    if (onlyWithComment.value && !payload.comment) {
      await fetchMyReviews()
    }
  } catch {
    // 錯誤訊息由攔截器統一提示
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  await Promise.all([fetchStoresLookup(), fetchMyReviews()])
})
</script>

<style scoped>
.history-top-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 20px;
}
.history-controls {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 14px;
}
.history-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.history-card {
  border-radius: 10px;
}
.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.drink-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.drink-title {
  font-size: 16px;
  color: #111827;
}
.store-tag {
  cursor: pointer;
}
.store-tag:hover {
  color: #409eff;
  border-color: #409eff;
}
.action-meta {
  display: flex;
  align-items: center;
  gap: 10px;
}
.edited-badge {
  font-size: 12px;
  color: #9ca3af;
  font-style: italic;
}
.time-text {
  font-size: 12px;
  color: #6b7280;
}
.comment-body {
  margin: 10px 0 0;
  color: #374151;
  font-size: 14px;
  line-height: 1.6;
  white-space: pre-wrap;
}
.pagination-wrap {
  display: flex;
  justify-content: center;
  margin-top: 16px;
}
</style>