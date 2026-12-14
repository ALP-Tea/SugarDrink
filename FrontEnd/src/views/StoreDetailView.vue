<template>
  <div>
    <div class="page-top-bar">
      <el-page-header @back="$router.push('/')" :content="storeTitle" />
      <el-button type="primary" size="large" @click="reviewDrawerVisible = true">
        💬 顧客評論（{{ allStoreReviews.length }} 則）
      </el-button>
    </div>

    <el-card v-if="topRatedProducts.length" shadow="never" class="recommend-box">
      <div class="recommend-header">🏆 本店最高評分推薦</div>
      <div class="recommend-list">
        <div
          v-for="(item, index) in topRatedProducts"
          :key="item.product_id"
          class="recommend-pill"
          @click="openReviewModal(item)"
        >
          <span class="rank-tag">TOP {{ index + 1 }}</span>
          <span class="drink-name">{{ item.product_name }}</span>
          <span class="drink-price">${{ item.sell_price }}</span>
          <span class="drink-score">⭐ {{ Number(item.avg_rating).toFixed(1) }} / 10</span>
        </div>
      </div>
    </el-card>

    <el-card shadow="never" style="margin-bottom: 16px">
      <el-form inline class="filter-bar">
        <el-form-item label="飲品分類">
          <el-select v-model="selectedCategory" placeholder="全部分類" clearable style="width: 150px">
            <el-option
              v-for="cat in FIXED_CATEGORIES"
              :key="cat"
              :label="cat"
              :value="cat"
            />
          </el-select>
        </el-form-item>

        <el-form-item label="排序方式">
          <el-select v-model="sortOrder" style="width: 185px" @change="handleSelectSortChange">
            <el-option label="預設排序" value="default" />
            <el-option label="價格：由低到高 ↑" value="price_asc" />
            <el-option label="價格：由高到低 ↓" value="price_desc" />
            <el-option label="評分：由高到低 ↓" value="rating_desc" />
            <el-option label="評分：由低到高 ↑" value="rating_asc" />
          </el-select>
        </el-form-item>

        <el-form-item label="搜尋飲品">
          <el-input
            v-model="searchKeyword"
            placeholder="輸入飲品名稱..."
            clearable
            style="width: 170px"
          />
        </el-form-item>

        <el-form-item v-if="selectedCategory || sortOrder !== 'default' || searchKeyword">
          <el-button @click="resetFilters">重置條件</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-table
      ref="tableRef"
      :data="displayedProducts"
      border
      stripe
      empty-text="沒有符合篩選條件的飲品"
      @sort-change="handleTableSortChange"
    >
      <el-table-column prop="product_name" label="飲品名稱" min-width="170" />

      <el-table-column label="分類" width="170">
        <template #default="{ row }">
          <el-tag
            v-for="c in (row.categories || [])"
            :key="c"
            size="small"
            style="margin-right: 4px; cursor: pointer"
            @click="selectedCategory = c"
          >
            {{ c }}
          </el-tag>
        </template>
      </el-table-column>

      <el-table-column prop="sell_price" label="價格 (NT$)" width="135" sortable="custom">
        <template #default="{ row }">
          <span style="font-weight: 600">${{ row.sell_price }}</span>
        </template>
      </el-table-column>

      <el-table-column prop="avg_rating" label="顧客評分 (1-10)" width="250" sortable="custom">
        <template #default="{ row }">
          <div class="rating-cell">
            <el-rate
              :model-value="(Number(row.avg_rating) || 0) / 2"
              disabled
              allow-half
            />
            <span class="score-num">
              {{ row.avg_rating ? Number(row.avg_rating).toFixed(1) : '0.0' }} 分
            </span>
            <span class="rating-count">({{ row.rating_count || 0 }}則)</span>
          </div>
        </template>
      </el-table-column>

      <el-table-column label="操作" width="225">
        <template #default="{ row }">
          <el-button size="small" type="primary" @click="handleReviewButtonClick(row)">
            {{ userStore.isLoggedIn ? '評論 / 評分' : '登入後評論' }}
          </el-button>
          <el-button
            size="small"
            :type="isFavorited(row.product_id) ? 'danger' : 'default'"
            :plain="!isFavorited(row.product_id)"
            @click="toggleFavorite(row)"
          >
            {{ isFavorited(row.product_id) ? '❤️ 已收藏' : '🤍 收藏' }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-drawer
      v-model="reviewDrawerVisible"
      title="💬 本店顧客評論區"
      size="min(620px, 92vw)"
      :modal="false"
      :lock-scroll="false"
      destroy-on-close
    >
      <div class="drawer-toolbar">
        <el-select
          v-model="reviewFilterProductId"
          placeholder="全部飲品"
          clearable
          style="width: 175px"
        >
          <el-option
            v-for="p in products"
            :key="p.product_id"
            :label="p.is_available === false ? `${p.product_name}（已下架）` : p.product_name"
            :value="p.product_id"
          />
        </el-select>

        <el-select v-model="reviewSortBy" style="width: 175px">
          <el-option label="最新時間 ↓" value="time_desc" />
          <el-option label="最舊時間 ↑" value="time_asc" />
          <el-option label="評分由高到低 ↓" value="score_desc" />
          <el-option label="評分由低到高 ↑" value="score_asc" />
        </el-select>

        <el-tag type="info" effect="plain">
          {{ groupedReviews.length }} 位顧客 / 共 {{ totalFilteredReviews }} 則
        </el-tag>
      </div>

      <div v-if="pagedGroupedReviews.length" class="drawer-list">
        <div
          v-for="group in pagedGroupedReviews"
          :key="group.user_id"
          class="user-group-card"
        >
          <div class="group-header">
            <div class="group-user">
              <strong class="group-user-name">{{ group.user_id }}</strong>
              <el-tag size="small" type="info" effect="plain">
                共 {{ group.reviews.length }} 則評論
              </el-tag>
              <el-tag size="small" type="warning" effect="plain">
                最高 {{ group.maxScore }} 分
              </el-tag>
            </div>
            <span class="time-text">
              最新：{{ group.latestReview.updated_at || group.latestReview.created_at || '' }}
            </span>
          </div>

          <div class="review-entry is-primary">
            <div class="entry-meta">
              <el-tag size="small" effect="plain">{{ group.latestReview.product_name }}</el-tag>
              <el-tag size="small" type="warning" effect="plain">
                ⭐ {{ group.latestReview.score }} / 10 分
              </el-tag>
              <span v-if="group.latestReview.is_edited" class="edited-badge">(已編輯)</span>
              <span class="entry-time">
                {{ group.latestReview.updated_at || group.latestReview.created_at || '' }}
              </span>
              <div v-if="isOwnReview(group.latestReview)" class="entry-actions">
                <el-button
                  size="small"
                  link
                  type="primary"
                  @click="startEditReview(group.latestReview)"
                >
                  ✏️ 編輯
                </el-button>
                <el-button
                  size="small"
                  link
                  type="danger"
                  @click="deleteOwnReview(group.latestReview)"
                >
                  🗑️ 刪除
                </el-button>
              </div>
            </div>
            <p class="feed-comment">
              {{ group.latestReview.comment || '（僅評分，無文字評論）' }}
            </p>
          </div>

          <template v-if="group.olderReviews.length">
            <div class="group-expand-bar">
              <el-button
                link
                type="primary"
                size="small"
                @click="toggleGroupExpand(group.user_id)"
              >
                {{
                  expandedUsers.has(group.user_id)
                    ? '▲ 收合較早評論'
                    : `▼ 查看此人其他 ${group.olderReviews.length} 則評論`
                }}
              </el-button>
            </div>

            <div v-if="expandedUsers.has(group.user_id)" class="older-reviews-box">
              <div
                v-for="r in group.olderReviews"
                :key="r.review_key"
                class="review-entry is-older"
              >
                <div class="entry-meta">
                  <el-tag size="small" effect="plain">{{ r.product_name }}</el-tag>
                  <el-tag size="small" type="warning" effect="plain">
                    ⭐ {{ r.score }} / 10 分
                  </el-tag>
                  <span v-if="r.is_edited" class="edited-badge">(已編輯)</span>
                  <span class="entry-time">
                    {{ r.updated_at || r.created_at || '' }}
                  </span>
                  <div v-if="isOwnReview(r)" class="entry-actions">
                    <el-button
                      size="small"
                      link
                      type="primary"
                      @click="startEditReview(r)"
                    >
                      ✏️ 編輯
                    </el-button>
                    <el-button
                      size="small"
                      link
                      type="danger"
                      @click="deleteOwnReview(r)"
                    >
                      🗑️ 刪除
                    </el-button>
                  </div>
                </div>
                <p class="feed-comment">
                  {{ r.comment || '（僅評分，無文字評論）' }}
                </p>
              </div>
            </div>
          </template>
        </div>
      </div>

      <el-empty
        v-else
        description="目前還沒有符合條件的顧客評論"
        :image-size="60"
      />

      <div v-if="groupedReviews.length > PAGE_SIZE" class="drawer-pagination">
        <el-pagination
          v-model:current-page="reviewCurrentPage"
          :page-size="PAGE_SIZE"
          :total="groupedReviews.length"
          layout="prev, pager, next"
          background
        />
      </div>
    </el-drawer>

    <el-dialog
      v-model="dialogVisible"
      :title="editingTarget ? `編輯評論：${currentProduct?.product_name}` : `評價飲品：${currentProduct?.product_name}`"
      width="540px"
      @closed="cancelEditMode"
    >
      <div v-if="!editingTarget && productReviews.length" class="review-list">
        <h4>此飲品的顧客評論（共 {{ productReviews.length }} 則）</h4>
        <div v-for="r in productReviews" :key="r.review_key" class="review-item">
          <div class="review-meta">
            <strong>{{ r.user_id }}</strong>
            <el-tag size="small" type="warning" effect="plain">⭐ {{ r.score }} / 10 分</el-tag>
            <span v-if="r.is_edited" class="edited-badge">(已編輯)</span>
            <div v-if="isOwnReview(r)" class="entry-actions">
              <el-button
                size="small"
                link
                type="primary"
                @click="startEditReview(r)"
              >
                ✏️ 編輯
              </el-button>
              <el-button
                size="small"
                link
                type="danger"
                @click="deleteOwnReview(r)"
              >
                🗑️ 刪除
              </el-button>
            </div>
          </div>
          <p>{{ r.comment || '（無文字評論）' }}</p>
        </div>
      </div>
      <el-empty v-else-if="!editingTarget" description="尚無評論，搶先留下第一則評價吧！" :image-size="60" />

      <el-divider v-if="!editingTarget" />

      <el-form :model="reviewForm" label-width="95px">
        <el-form-item label="評分 (1-10)">
          <div style="display: flex; align-items: center; gap: 14px; width: 100%">
            <el-slider v-model="reviewForm.score" :min="1" :max="10" :step="1" style="flex: 1" />
            <el-input-number v-model="reviewForm.score" :min="1" :max="10" size="small" style="width: 100px" />
          </div>
        </el-form-item>
        <el-form-item label="評論內容">
          <el-input
            v-model="reviewForm.comment"
            type="textarea"
            :rows="3"
            maxlength="500"
            show-word-limit
            placeholder="分享甜度冰塊建議或口感（最多 500 字）..."
          />
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitReview">
          {{ editingTarget ? '儲存修改' : '送出評論' }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import request from '../api/request'
import { useUserStore } from '../stores/user'

const FIXED_CATEGORIES = ['純茶', '奶類', '調飲', '果茶', '其他']
const PAGE_SIZE = 10

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const storeId = Number(route.params.id)
const storeInfo = ref(null)
const products = ref([])
const tableRef = ref(null)
const syncingSort = ref(false)

const selectedCategory = ref('')
const sortOrder = ref('default')
const searchKeyword = ref('')

const favoriteProductIds = ref(new Set())

const allStoreReviews = ref([])
const reviewDrawerVisible = ref(false)
const reviewFilterProductId = ref(null)
const reviewSortBy = ref('time_desc')
const reviewCurrentPage = ref(1)
const expandedUsers = ref(new Set())

const dialogVisible = ref(false)
const currentProduct = ref(null)
const editingTarget = ref(null)
const submitting = ref(false)
const reviewForm = ref({ score: 8, comment: '' })

const currentUserId = computed(() =>
  String(userStore.userInfo?.user_id || userStore.userId || '').trim()
)

const isOwnReview = (review) => {
  if (!userStore.isLoggedIn || !currentUserId.value) return false
  return String(review.user_id || '').trim() === currentUserId.value
}

const formatNow = () => {
  const d = new Date()
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}/${pad(d.getMonth() + 1)}/${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

const parseTimestamp = (review) => {
  const raw = review.updated_at || review.created_at
  if (!raw) return 0
  const normalized = String(raw).replace(/\//g, '-')
  const ts = Date.parse(normalized)
  return Number.isNaN(ts) ? 0 : ts
}

const normalizeReview = (r, fallbackProduct = null) => {
  const pid = Number(r.product_id ?? fallbackProduct?.product_id ?? 0)
  const pname =
    r.product_name ||
    fallbackProduct?.product_name ||
    products.value.find((p) => Number(p.product_id) === pid)?.product_name ||
    `飲品 #${pid}`
  const uid = r.user_id || '匿名顧客'
  return {
    review_key: r.review_key || `${storeId}_${pid}_${uid}`,
    store_id: Number(r.store_id ?? storeId),
    store_name: storeInfo.value ? `${storeInfo.value.brand_name} - ${storeInfo.value.store_name}` : `店家 #${storeId}`,
    product_id: pid,
    product_name: pname,
    user_id: uid,
    score: Number(r.score) || 1,
    comment: r.comment ?? '',
    is_edited: Boolean(r.is_edited),
    created_at: r.created_at || '',
    updated_at: r.updated_at || ''
  }
}

const storeTitle = computed(() =>
  storeInfo.value ? `${storeInfo.value.brand_name} - ${storeInfo.value.store_name}` : `店家 #${storeId} 菜單`
)

// 店主下架（is_available = false）的飲料不列在顧客看到的菜單與推薦中；
// 它的評論仍保留在評論抽屜，飲品選單會標示「已下架」。
const availableProducts = computed(() =>
  products.value.filter((p) => p.is_available !== false)
)

const topRatedProducts = computed(() => {
  return [...availableProducts.value]
    .filter((p) => (Number(p.avg_rating) || 0) > 0)
    .sort((a, b) => (Number(b.avg_rating) || 0) - (Number(a.avg_rating) || 0))
    .slice(0, 3)
})

const displayedProducts = computed(() => {
  let list = [...availableProducts.value]

  if (selectedCategory.value) {
    list = list.filter(
      (p) => Array.isArray(p.categories) && p.categories.includes(selectedCategory.value)
    )
  }

  if (searchKeyword.value.trim()) {
    const kw = searchKeyword.value.trim().toLowerCase()
    list = list.filter((p) => (p.product_name || '').toLowerCase().includes(kw))
  }

  const priceOf = (item) => Number(item.sell_price) || 0
  const ratingOf = (item) => Number(item.avg_rating) || 0

  if (sortOrder.value === 'price_asc') {
    list.sort((a, b) => priceOf(a) - priceOf(b) || ratingOf(b) - ratingOf(a))
  } else if (sortOrder.value === 'price_desc') {
    list.sort((a, b) => priceOf(b) - priceOf(a) || ratingOf(b) - ratingOf(a))
  } else if (sortOrder.value === 'rating_desc') {
    list.sort((a, b) => ratingOf(b) - ratingOf(a) || priceOf(a) - priceOf(b))
  } else if (sortOrder.value === 'rating_asc') {
    list.sort((a, b) => ratingOf(a) - ratingOf(b) || priceOf(a) - priceOf(b))
  }

  return list
})

const totalFilteredReviews = computed(() => {
  if (!reviewFilterProductId.value) return allStoreReviews.value.length
  return allStoreReviews.value.filter(
    (r) => Number(r.product_id) === Number(reviewFilterProductId.value)
  ).length
})

const groupedReviews = computed(() => {
  const baseList = reviewFilterProductId.value
    ? allStoreReviews.value.filter(
        (r) => Number(r.product_id) === Number(reviewFilterProductId.value)
      )
    : [...allStoreReviews.value]

  const map = new Map()
  for (const r of baseList) {
    const uid = r.user_id || '匿名顧客'
    if (!map.has(uid)) {
      map.set(uid, [])
    }
    map.get(uid).push(r)
  }

  const groups = Array.from(map.entries()).map(([uid, items]) => {
    const sortedByTimeDesc = [...items].sort((a, b) => parseTimestamp(b) - parseTimestamp(a))
    const latestReview = sortedByTimeDesc[0]
    const olderReviews = sortedByTimeDesc.slice(1)
    const latestTs = parseTimestamp(latestReview)
    const scores = items.map((x) => Number(x.score) || 0)
    const maxScore = Math.max(...scores)
    const minScore = Math.min(...scores)

    return {
      user_id: uid,
      reviews: sortedByTimeDesc,
      latestReview,
      olderReviews,
      latestTs,
      maxScore,
      minScore
    }
  })

  if (reviewSortBy.value === 'time_desc') {
    groups.sort((a, b) => b.latestTs - a.latestTs || b.maxScore - a.maxScore)
  } else if (reviewSortBy.value === 'time_asc') {
    groups.sort((a, b) => a.latestTs - b.latestTs || a.minScore - b.minScore)
  } else if (reviewSortBy.value === 'score_desc') {
    groups.sort((a, b) => b.maxScore - a.maxScore || b.latestTs - a.latestTs)
  } else if (reviewSortBy.value === 'score_asc') {
    groups.sort((a, b) => a.minScore - b.minScore || b.latestTs - a.latestTs)
  }

  return groups
})

const pagedGroupedReviews = computed(() => {
  const start = (reviewCurrentPage.value - 1) * PAGE_SIZE
  return groupedReviews.value.slice(start, start + PAGE_SIZE)
})

const toggleGroupExpand = (uid) => {
  const next = new Set(expandedUsers.value)
  if (next.has(uid)) {
    next.delete(uid)
  } else {
    next.add(uid)
  }
  expandedUsers.value = next
}

watch([reviewFilterProductId, reviewSortBy], () => {
  reviewCurrentPage.value = 1
})

watch(groupedReviews, (list) => {
  const maxPage = Math.max(1, Math.ceil(list.length / PAGE_SIZE))
  if (reviewCurrentPage.value > maxPage) {
    reviewCurrentPage.value = maxPage
  }
})

const productReviews = computed(() => {
  if (!currentProduct.value) return []
  return allStoreReviews.value.filter(
    (r) => Number(r.product_id) === Number(currentProduct.value.product_id)
  )
})

const handleSelectSortChange = (val) => {
  if (!tableRef.value) return
  syncingSort.value = true
  if (val === 'default') {
    tableRef.value.clearSort()
  } else if (val === 'price_asc') {
    tableRef.value.sort('sell_price', 'ascending')
  } else if (val === 'price_desc') {
    tableRef.value.sort('sell_price', 'descending')
  } else if (val === 'rating_desc') {
    tableRef.value.sort('avg_rating', 'descending')
  } else if (val === 'rating_asc') {
    tableRef.value.sort('avg_rating', 'ascending')
  }
  syncingSort.value = false
}

const handleTableSortChange = ({ prop, order }) => {
  if (syncingSort.value) return
  if (!order) {
    sortOrder.value = 'default'
  } else if (prop === 'sell_price') {
    sortOrder.value = order === 'ascending' ? 'price_asc' : 'price_desc'
  } else if (prop === 'avg_rating') {
    sortOrder.value = order === 'ascending' ? 'rating_asc' : 'rating_desc'
  }
}

const resetFilters = () => {
  selectedCategory.value = ''
  sortOrder.value = 'default'
  searchKeyword.value = ''
  tableRef.value?.clearSort()
}

const fetchMenu = async () => {
  try {
    const res = await request.get(`/stores/${storeId}/menu`)
    if (Array.isArray(res)) {
      products.value = res
    } else {
      storeInfo.value = res.store || null
      products.value = res.menu || res.products || []
    }
  } catch {
    products.value = []
  }
}

const fetchAllStoreReviews = async () => {
  try {
    const res = await request.get(`/stores/${storeId}/ratings`, { silentError: true })
    const list = Array.isArray(res) ? res : (res?.ratings || res?.reviews || [])
    allStoreReviews.value = list.map((r) => normalizeReview(r))
    return
  } catch {
    // 改走逐飲品查詢評論
  }

  if (!products.value.length) return
  const results = await Promise.all(
    products.value.map(async (p) => {
      try {
        const r = await request.get(`/stores/${storeId}/products/${p.product_id}/ratings`, {
          silentError: true
        })
        const arr = Array.isArray(r) ? r : (r?.ratings || r?.reviews || [])
        return arr.map((item) => normalizeReview(item, p))
      } catch {
        return []
      }
    })
  )
  allStoreReviews.value = results.flat()
}

const fetchMyFavorites = async () => {
  if (!userStore.isLoggedIn) return
  try {
    const res = await request.get('/favorites', { silentError: true })
    const list = Array.isArray(res) ? res : (res?.favorites || res?.items || [])
    const ids = list
      .filter((f) => Number(f.store_id) === storeId)
      .map((f) => Number(f.product_id))
    favoriteProductIds.value = new Set(ids)
  } catch {
    favoriteProductIds.value = new Set()
  }
}

const isFavorited = (productId) => favoriteProductIds.value.has(Number(productId))

const toggleFavorite = async (product) => {
  if (!userStore.isLoggedIn) {
    ElMessage.warning('請先登入後再收藏飲品')
    return router.push('/login')
  }
  const pid = Number(product.product_id)
  try {
    await request.post(`/favorites/${storeId}/${pid}`)
    const next = new Set(favoriteProductIds.value)
    if (next.has(pid)) {
      next.delete(pid)
      ElMessage.info(`已取消收藏「${product.product_name}」`)
    } else {
      next.add(pid)
      ElMessage.success(`已加入最愛「${product.product_name}」`)
    }
    favoriteProductIds.value = next
  } catch {
    // 由請求攔截器統一顯示錯誤訊息
  }
}

const handleReviewButtonClick = (product) => {
  if (!userStore.isLoggedIn) {
    ElMessage.warning('請先登入帳號後才能發表或編輯評論')
    return router.push('/login')
  }
  openReviewModal(product)
}

const openReviewModal = async (product) => {
  currentProduct.value = product
  editingTarget.value = null
  reviewForm.value = { score: 8, comment: '' }
  dialogVisible.value = true

  try {
    const res = await request.get(`/stores/${storeId}/products/${product.product_id}/ratings`, {
      silentError: true
    })
    const arr = Array.isArray(res) ? res : (res?.ratings || res?.reviews || [])
    const normalized = arr.map((r) => normalizeReview(r, product))
    const others = allStoreReviews.value.filter(
      (r) => Number(r.product_id) !== Number(product.product_id)
    )
    allStoreReviews.value = [...normalized, ...others]
  } catch {
    // 保留現有評論狀態
  }
}

const startEditReview = (review) => {
  if (!isOwnReview(review)) {
    return ElMessage.warning('只能編輯自己發表的評論')
  }
  currentProduct.value = products.value.find(
    (p) => Number(p.product_id) === Number(review.product_id)
  ) || {
    product_id: review.product_id,
    product_name: review.product_name
  }
  editingTarget.value = review
  reviewForm.value = {
    score: Number(review.score) || 8,
    comment: review.comment || ''
  }
  dialogVisible.value = true
}

const deleteOwnReview = async (review) => {
  if (!isOwnReview(review)) {
    return ElMessage.warning('只能刪除自己發表的評論')
  }
  try {
    await ElMessageBox.confirm(
      `確定要刪除「${review.product_name}」的這則評分與評論嗎？`,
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

  const sid = Number(review.store_id ?? storeId)
  const pid = Number(review.product_id)
  const uid = String(review.user_id || currentUserId.value || '').trim()

  try {
    await request.delete(`/stores/${sid}/products/${pid}/rating`)
    allStoreReviews.value = allStoreReviews.value.filter(
      (r) =>
        !(
          Number(r.store_id) === sid &&
          Number(r.product_id) === pid &&
          String(r.user_id || '').trim() === uid
        )
    )
    ElMessage.success('評論已刪除！')
    await fetchMenu()
  } catch {
    // 錯誤訊息由攔截器統一提示
  }
}

const cancelEditMode = () => {
  editingTarget.value = null
  submitting.value = false
}

const submitReview = async () => {
  if (submitting.value) return
  if (!userStore.isLoggedIn) {
    ElMessage.warning('請先登入帳號後再進行評分與評論')
    return router.push('/login')
  }
  if (reviewForm.value.score < 1 || reviewForm.value.score > 10) {
    return ElMessage.warning('請給予 1 到 10 分的評分')
  }

  submitting.value = true
  const pid = Number(currentProduct.value.product_id)
  const isEditing = Boolean(editingTarget.value)
  const payload = {
    score: Number(reviewForm.value.score),
    comment: (reviewForm.value.comment || '').trim()
  }

  try {
    const endpoint = `/stores/${storeId}/products/${pid}/rating`
    const saved = isEditing
      ? await request.put(endpoint, payload)
      : await request.post(endpoint, payload)

    const nowStr = formatNow()
    const uid = currentUserId.value || '我'
    const key = `${storeId}_${pid}_${uid}`
    const existingIdx = allStoreReviews.value.findIndex((r) => r.review_key === key)

    if (existingIdx !== -1) {
      const prev = allStoreReviews.value[existingIdx]
      allStoreReviews.value[existingIdx] = {
        ...prev,
        score: payload.score,
        comment: payload.comment,
        is_edited: saved?.is_edited ?? true,
        updated_at: saved?.updated_at || nowStr
      }
      ElMessage.success('評論已更新！')
    } else {
      const newEntry = normalizeReview(
        {
          review_key: key,
          store_id: storeId,
          product_id: pid,
          product_name: currentProduct.value.product_name,
          user_id: uid,
          score: payload.score,
          comment: payload.comment,
          is_edited: saved?.is_edited ?? isEditing,
          created_at: nowStr,
          updated_at: saved?.updated_at || nowStr
        },
        currentProduct.value
      )
      allStoreReviews.value = [newEntry, ...allStoreReviews.value]
      ElMessage.success(isEditing ? '評論已更新！' : '評分與評論已送出！')
    }

    dialogVisible.value = false
    await fetchMenu()
  } catch (err) {
    if (err?.response?.status === 401) {
      ElMessage.warning('登入狀態已過期，請重新登入')
      router.push('/login')
    }
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  await fetchMenu()
  await Promise.all([fetchAllStoreReviews(), fetchMyFavorites()])
})
</script>

<style scoped>
.page-top-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 20px;
}
.recommend-box {
  margin-bottom: 16px;
  background: linear-gradient(90deg, #fffbeb, #fef3c7);
  border: 1px solid #fde68a;
}
.recommend-header {
  font-weight: 700;
  color: #92400e;
  margin-bottom: 10px;
  font-size: 16px;
}
.recommend-list {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.recommend-pill {
  display: flex;
  align-items: center;
  gap: 8px;
  background: #ffffff;
  border: 1px solid #fcd34d;
  border-radius: 8px;
  padding: 8px 14px;
  cursor: pointer;
  transition: transform 0.15s;
}
.recommend-pill:hover {
  transform: translateY(-2px);
}
.rank-tag {
  background: #d97706;
  color: #fff;
  font-size: 12px;
  font-weight: 700;
  padding: 2px 6px;
  border-radius: 4px;
}
.drink-name {
  font-weight: 600;
  color: #1f2937;
}
.drink-price {
  color: #6b7280;
  font-size: 13px;
}
.drink-score {
  color: #d97706;
  font-weight: 600;
  font-size: 13px;
}
.filter-bar :deep(.el-form-item) {
  margin-bottom: 0;
}
.rating-cell {
  display: flex;
  align-items: center;
  gap: 6px;
}
.score-num {
  color: #ff9900;
  font-weight: 600;
  font-size: 14px;
}
.rating-count {
  font-size: 12px;
  color: #888;
}
.drawer-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding-bottom: 14px;
  border-bottom: 1px solid #e5e7eb;
}
.drawer-list {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.user-group-card {
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  padding: 14px 16px;
  background: #ffffff;
}
.group-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding-bottom: 10px;
  margin-bottom: 10px;
  border-bottom: 1px dashed #e5e7eb;
}
.group-user {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.group-user-name {
  font-size: 16px;
  color: #111827;
}
.review-entry {
  padding: 4px 0;
}
.review-entry.is-older {
  padding-top: 10px;
  margin-top: 10px;
  border-top: 1px solid #f3f4f6;
}
.entry-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.entry-time {
  font-size: 12px;
  color: #9ca3af;
}
.entry-actions {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-left: auto;
}
.group-expand-bar {
  margin-top: 8px;
}
.older-reviews-box {
  margin-top: 8px;
  padding: 10px 12px;
  border-radius: 8px;
  background: #f9fafb;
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
.feed-comment {
  margin: 8px 0 0;
  color: #1f2937;
  font-size: 14px;
  white-space: pre-wrap;
  line-height: 1.6;
}
.drawer-pagination {
  display: flex;
  justify-content: center;
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px solid #e5e7eb;
}
.review-list {
  max-height: 220px;
  overflow-y: auto;
}
.review-item {
  border-bottom: 1px solid #eee;
  padding: 10px 0;
}
.review-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.review-item p {
  margin: 6px 0 0;
  color: #4b5563;
  white-space: pre-wrap;
}
</style>