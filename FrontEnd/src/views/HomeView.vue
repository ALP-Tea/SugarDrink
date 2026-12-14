<template>
  <div>
    <el-card v-if="marqueeDrinks.length" shadow="never" class="marquee-card">
      <div class="marquee-inner">
        <span class="marquee-badge">🔥 本月熱門 TOP 5</span>
        <div
          class="marquee-viewport"
          :class="{ 'is-animated': marqueeDrinks.length > 1 }"
        >
          <div class="marquee-track">
            <div
              v-for="(drink, idx) in marqueeDrinks"
              :key="`a-${drink.product_id}-${idx}`"
              class="marquee-chip"
              @click="goToDrinkStore(drink)"
            >
              <span class="rank-pill">#{{ idx + 1 }}</span>
              <strong class="drink-title">{{ drink.product_name }}</strong>
              <span class="brand-sub">{{ drink.brand_name }}</span>
              <span class="score-tag">
                ★ {{ Number(drink.weighted_score ?? drink.balanced_avg ?? 0).toFixed(1) }}
                <small>({{ drink.rating_count || 0 }}則)</small>
              </span>
            </div>
          </div>

          <div
            v-if="marqueeDrinks.length > 1"
            class="marquee-track"
            aria-hidden="true"
          >
            <div
              v-for="(drink, idx) in marqueeDrinks"
              :key="`b-${drink.product_id}-${idx}`"
              class="marquee-chip"
              @click="goToDrinkStore(drink)"
            >
              <span class="rank-pill">#{{ idx + 1 }}</span>
              <strong class="drink-title">{{ drink.product_name }}</strong>
              <span class="brand-sub">{{ drink.brand_name }}</span>
              <span class="score-tag">
                ★ {{ Number(drink.weighted_score ?? drink.balanced_avg ?? 0).toFixed(1) }}
                <small>({{ drink.rating_count || 0 }}則)</small>
              </span>
            </div>
          </div>
        </div>
      </div>
    </el-card>

    <el-card shadow="never">
      <el-form inline>
        <el-form-item label="城市">
          <el-select
            v-model="filters.city"
            placeholder="全部城市"
            clearable
            filterable
            @change="handleCityChange"
            style="width: 130px"
          >
            <el-option
              v-for="city in cityOptions"
              :key="city"
              :label="city"
              :value="city"
            />
          </el-select>
        </el-form-item>

        <el-form-item label="行政區">
          <el-select
            v-model="filters.district"
            placeholder="全部地區"
            clearable
            filterable
            @change="fetchStores({ trackSearch: true })"
            style="width: 140px"
          >
            <el-option
              v-for="dist in availableDistricts"
              :key="dist"
              :label="dist"
              :value="dist"
            />
          </el-select>
        </el-form-item>

        <el-form-item label="飲品分類">
          <el-select
            v-model="filters.category"
            placeholder="全部分類"
            clearable
            @change="fetchStores({ trackSearch: true })"
            style="width: 140px"
          >
            <el-option
              v-for="cat in FIXED_CATEGORIES"
              :key="cat"
              :label="cat"
              :value="cat"
            />
          </el-select>
        </el-form-item>

        <el-form-item label="飲料關鍵字">
          <el-input
            v-model="filters.product_name"
            placeholder="如：珍珠"
            clearable
            @change="fetchStores({ trackSearch: true })"
            style="width: 140px"
          />
        </el-form-item>

        <el-form-item>
          <el-button type="primary" :loading="loading" @click="fetchStores({ trackSearch: true })">
            搜尋
          </el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-row :gutter="20" style="margin-top: 20px">
      <el-col
        :xs="24"
        :sm="12"
        :md="8"
        v-for="s in stores"
        :key="s.store_id"
        style="margin-bottom: 20px"
      >
        <el-card shadow="hover" class="store-card" @click="openStoreDetail(s.store_id, 'home_card')">
          <div class="card-top">
            <h3>{{ s.brand_name }} - {{ s.store_name }}</h3>
            <el-tag
              v-if="s.operating_status"
              size="small"
              :type="['OPEN', 'open', '營業中'].includes(s.operating_status) ? 'success' : 'info'"
            >
              {{ ['OPEN', 'open', '營業中'].includes(s.operating_status) ? '營業中' : s.operating_status }}
            </el-tag>
          </div>
          <p class="region">
            <el-icon><Location /></el-icon> {{ s.city_name }} {{ s.district_name }}
          </p>
          <el-button type="primary" link>查看菜單與評論 →</el-button>
        </el-card>
      </el-col>
    </el-row>

    <el-empty v-if="!loading && !stores.length" description="查無符合條件的店家" style="margin-top: 40px" />
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import request from '../api/request'

const FIXED_CATEGORIES = ['純茶', '奶類', '調飲', '果茶', '其他']

const normalizeRegionText = (val) => (typeof val === 'string' ? val.trim() : '')

const getSessionId = () => {
  try {
    let sid = sessionStorage.getItem('behavior_session_id')
    if (!sid) {
      sid = `sess_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`
      sessionStorage.setItem('behavior_session_id', sid)
    }
    return sid
  } catch {
    return null
  }
}

const router = useRouter()
const marqueeDrinks = ref([])
const allStoresCache = ref([])
const regions = ref([])

const filters = ref({
  city: '',
  district: '',
  category: '',
  product_name: ''
})

const stores = ref([])
const loading = ref(false)

const cityDistrictMap = computed(() => {
  const map = new Map()
  const addRegion = (rawCity, rawDistricts) => {
    const city = normalizeRegionText(rawCity)
    if (!city) return
    if (!map.has(city)) {
      map.set(city, new Set())
    }
    for (const raw of rawDistricts) {
      const district = normalizeRegionText(raw)
      if (district) {
        map.get(city).add(district)
      }
    }
  }

  if (regions.value.length) {
    // 完整的城市／行政區清單（來自 /stores/regions）
    for (const r of regions.value) {
      addRegion(r?.city_name, Array.isArray(r?.districts) ? r.districts : [])
    }
  } else {
    // 備援：取不到 /stores/regions 時，從店家列表推算（搜尋最多 50 筆，選項可能不完整）
    const sourceList = allStoresCache.value.length ? allStoresCache.value : stores.value
    for (const s of sourceList) {
      addRegion(s?.city_name, [s?.district_name])
    }
  }
  return map
})

const cityOptions = computed(() => {
  return Array.from(cityDistrictMap.value.keys()).sort((a, b) =>
    a.localeCompare(b, 'zh-Hant')
  )
})

const availableDistricts = computed(() => {
  const selectedCity = normalizeRegionText(filters.value.city)
  if (selectedCity) {
    const distSet = cityDistrictMap.value.get(selectedCity)
    return distSet
      ? Array.from(distSet).sort((a, b) => a.localeCompare(b, 'zh-Hant'))
      : []
  }

  const allSet = new Set()
  for (const distSet of cityDistrictMap.value.values()) {
    for (const dist of distSet) {
      allSet.add(dist)
    }
  }
  return Array.from(allSet).sort((a, b) => a.localeCompare(b, 'zh-Hant'))
})

const trackClickBehavior = (payload) => {
  request
    .post(
      '/behaviors/click',
      {
        session_id: getSessionId(),
        ...payload
      },
      { silentError: true }
    )
    .catch(() => {})
}

const trackSearchBehavior = (resultCount) => {
  const kw = filters.value.product_name.trim()
  const activeFilters = {}
  if (filters.value.city) activeFilters.city = filters.value.city
  if (filters.value.district) activeFilters.district = filters.value.district
  if (filters.value.category) activeFilters.category = filters.value.category

  const fallbackKeyword =
    kw ||
    [filters.value.city, filters.value.district, filters.value.category].filter(Boolean).join(' ')

  if (!fallbackKeyword) return

  request
    .post(
      '/behaviors/search',
      {
        keyword: fallbackKeyword,
        filters: activeFilters,
        result_count: resultCount,
        session_id: getSessionId()
      },
      { silentError: true }
    )
    .catch(() => {})
}

const openStoreDetail = (storeId, sourcePage = 'home') => {
  if (!storeId) return
  trackClickBehavior({
    target_type: 'store',
    target_id: String(storeId),
    store_id: Number(storeId),
    source_page: sourcePage
  })
  router.push(`/stores/${storeId}`)
}

const handleCityChange = () => {
  const selectedCity = normalizeRegionText(filters.value.city)
  const currentDistrict = normalizeRegionText(filters.value.district)
  if (selectedCity && currentDistrict) {
    const allowedDistricts = cityDistrictMap.value.get(selectedCity)
    if (!allowedDistricts || !allowedDistricts.has(currentDistrict)) {
      filters.value.district = ''
    }
  }
  fetchStores({ trackSearch: true })
}

const fetchTopMarquee = async () => {
  try {
    const res = await request.get('/products/top5', { silentError: true })
    const list = Array.isArray(res?.top_drinks) ? res.top_drinks : (Array.isArray(res) ? res : [])
    marqueeDrinks.value = list.slice(0, 5)
  } catch {
    marqueeDrinks.value = []
  }
}

const fetchRegions = async () => {
  try {
    const res = await request.get('/stores/regions', { silentError: true })
    regions.value = Array.isArray(res?.regions) ? res.regions : []
  } catch {
    regions.value = []
  }
}

const goToDrinkStore = (drink) => {
  const matched = drink?.store_id
    ? { store_id: drink.store_id }
    : allStoresCache.value.find((s) => s.brand_name === drink?.brand_name)

  if (matched?.store_id) {
    trackClickBehavior({
      target_type: 'banner',
      target_id: String(drink?.product_id || matched.store_id),
      store_id: Number(matched.store_id),
      product_id: drink?.product_id ? Number(drink.product_id) : null,
      source_page: 'top5_marquee',
      metadata: {
        product_name: drink?.product_name || '',
        brand_name: drink?.brand_name || ''
      }
    })
    return router.push(`/stores/${matched.store_id}`)
  }

  trackClickBehavior({
    target_type: 'banner',
    target_id: String(drink?.product_id || drink?.product_name || 'top5'),
    product_id: drink?.product_id ? Number(drink.product_id) : null,
    source_page: 'top5_marquee',
    metadata: {
      product_name: drink?.product_name || '',
      brand_name: drink?.brand_name || ''
    }
  })
  ElMessage.info(`推薦飲品：${drink.brand_name} - ${drink.product_name}`)
}

const storeHasExactCategory = async (storeId, categoryName) => {
  try {
    const res = await request.get(`/stores/${storeId}/menu`, { silentError: true })
    const menu = Array.isArray(res) ? res : (res?.menu || res?.products || [])
    // 只看上架中的飲料：店主下架的飲料不算這家店有賣
    return menu.some(
      (item) =>
        item.is_available !== false &&
        Array.isArray(item.categories) &&
        item.categories.includes(categoryName)
    )
  } catch {
    return false
  }
}

const fetchStores = async ({ trackSearch = false } = {}) => {
  loading.value = true
  try {
    const params = {}
    if (filters.value.city) params.city = filters.value.city
    if (filters.value.district) params.district = filters.value.district
    if (filters.value.product_name) params.product_name = filters.value.product_name

    const res = await request.get('/stores/search', { params })
    let list = Array.isArray(res) ? res : (Array.isArray(res?.stores) ? res.stores : [])

    if (!allStoresCache.value.length && !Object.keys(params).length) {
      allStoresCache.value = list
    }

    if (filters.value.category && list.length) {
      const checks = await Promise.all(
        list.map((s) => storeHasExactCategory(s.store_id, filters.value.category))
      )
      list = list.filter((_, idx) => checks[idx])
    }

    stores.value = list
    if (trackSearch) {
      trackSearchBehavior(list.length)
    }
  } catch {
    stores.value = []
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  await Promise.all([fetchStores({ trackSearch: false }), fetchTopMarquee(), fetchRegions()])
})
</script>

<style scoped>
.marquee-card {
  margin-bottom: 16px;
  background: linear-gradient(90deg, #fff7ed, #ffedd5);
  border: 1px solid #fed7aa;
}
.marquee-inner {
  display: flex;
  align-items: center;
  gap: 12px;
  overflow: hidden;
}
.marquee-badge {
  flex-shrink: 0;
  background: #ea580c;
  color: #fff;
  font-weight: 700;
  font-size: 13px;
  padding: 4px 10px;
  border-radius: 999px;
}
.marquee-viewport {
  display: flex;
  overflow: hidden;
  flex: 1;
  min-width: 0;
}
.marquee-track {
  display: flex;
  align-items: center;
  gap: 10px;
  padding-right: 10px;
  flex-shrink: 0;
}
.marquee-viewport.is-animated .marquee-track {
  animation: marquee-scroll 22s linear infinite;
}
.marquee-viewport.is-animated:hover .marquee-track {
  animation-play-state: paused;
}
@keyframes marquee-scroll {
  0% {
    transform: translateX(0);
  }
  100% {
    transform: translateX(-100%);
  }
}
.marquee-chip {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: #fff;
  border: 1px solid #fdba74;
  border-radius: 8px;
  padding: 6px 12px;
  cursor: pointer;
  transition: transform 0.15s;
}
.marquee-chip:hover {
  transform: translateY(-2px);
}
.rank-pill {
  font-weight: 700;
  color: #ea580c;
  font-size: 12px;
}
.drink-title {
  color: #111827;
  font-size: 14px;
}
.brand-sub {
  color: #6b7280;
  font-size: 12px;
}
.score-tag {
  color: #b45309;
  font-weight: 600;
  font-size: 12px;
}
.store-card {
  cursor: pointer;
  transition: transform 0.15s;
}
.store-card:hover {
  transform: translateY(-3px);
}
.card-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.card-top h3 {
  margin: 0;
  font-size: 17px;
}
.region {
  color: #6b7280;
  font-size: 14px;
  margin: 10px 0;
}
</style>