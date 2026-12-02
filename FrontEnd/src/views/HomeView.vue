<template>
  <div>
    <!-- 功能 1：對齊後端 /stores/search 查詢參數 + 大分類自動歸類 -->
    <el-card shadow="never">
      <el-form inline>
        <el-form-item label="城市">
          <el-select
            v-model="filters.city"
            placeholder="全部城市"
            clearable
            @change="fetchStores"
            style="width: 130px"
          >
            <el-option label="台北市" value="台北市" />
            <el-option label="新北市" value="新北市" />
            <el-option label="台中市" value="台中市" />
          </el-select>
        </el-form-item>

        <el-form-item label="行政區">
          <el-select
            v-model="filters.district"
            placeholder="全部地區"
            clearable
            @change="fetchStores"
            style="width: 130px"
          >
            <el-option label="大安區" value="大安區" />
            <el-option label="信義區" value="信義區" />
            <el-option label="中正區" value="中正區" />
            <el-option label="新店區" value="新店區" />
          </el-select>
        </el-form-item>

        <el-form-item label="種類">
          <el-select
            v-model="filters.categoryGroup"
            placeholder="全部種類"
            clearable
            @change="fetchStores"
            style="width: 155px"
          >
            <el-option
              v-for="g in categoryGroups"
              :key="g.value"
              :label="g.label"
              :value="g.value"
            />
          </el-select>
        </el-form-item>

        <el-form-item label="飲料關鍵字">
          <el-input
            v-model="filters.product_name"
            placeholder="如：珍珠"
            clearable
            @change="fetchStores"
            style="width: 140px"
          />
        </el-form-item>

        <el-form-item>
          <el-button type="primary" :loading="loading" @click="fetchStores">搜尋</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 店家卡片列表 -->
    <el-row :gutter="20" style="margin-top: 20px">
      <el-col
        :xs="24"
        :sm="12"
        :md="8"
        v-for="s in stores"
        :key="s.store_id"
        style="margin-bottom: 20px"
      >
        <el-card shadow="hover" class="store-card" @click="$router.push(`/stores/${s.store_id}`)">
          <div class="card-top">
            <h3>{{ s.brand_name }} - {{ s.store_name }}</h3>
            <el-tag
              size="small"
              :type="['OPEN', 'open', '營業中'].includes(s.operating_status) ? 'success' : 'info'"
            >
              {{ s.operating_status === 'OPEN' ? '營業中' : (s.operating_status || '營業中') }}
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
import { ref, onMounted } from 'vue'
import request from '../api/request'

// 大分類自動歸類規則（依字詞自動判斷，新增店鋪與分類時無需逐一列舉）
const categoryGroups = [
  { label: '純茶 / 原茶', value: 'pure_tea' },
  { label: '奶茶 / 鮮奶茶', value: 'milk_tea' },
  { label: '水果茶', value: 'fruit_tea' },
  { label: '奶蓋 / 特調', value: 'special_tea' },
  { label: '加料系', value: 'topping_tea' }
]

const matchCategoryGroup = (catName, groupKey) => {
  if (!catName || !groupKey) return true
  const name = String(catName)
  const hasMilkOrLatte = /奶|那堤|歐蕾/.test(name)
  const hasFruit = /果/.test(name)
  const hasSpecial = /蓋|多多|養樂多|特調/.test(name)
  const hasTopping = /料|凍|粿|珍珠|咀嚼/.test(name)
  const hasTea = /茶|烏龍|青|紅|綠/.test(name)

  if (groupKey === 'milk_tea') return hasMilkOrLatte
  if (groupKey === 'fruit_tea') return hasFruit
  if (groupKey === 'special_tea') return hasSpecial
  if (groupKey === 'topping_tea') return hasTopping
  if (groupKey === 'pure_tea') {
    return hasTea && !hasMilkOrLatte && !hasFruit && !hasSpecial && !hasTopping
  }
  return true
}

const filters = ref({
  city: '',
  district: '',
  categoryGroup: '',
  product_name: ''
})

const stores = ref([])
const loading = ref(false)

const storeHasMatchingCategory = async (storeId, groupKey) => {
  try {
    const res = await request.get(`/stores/${storeId}/menu`)
    const menu = Array.isArray(res) ? res : (res?.menu || res?.products || [])
    return menu.some((item) =>
      Array.isArray(item.categories) &&
      item.categories.some((cat) => matchCategoryGroup(cat, groupKey))
    )
  } catch {
    return false
  }
}

const fetchStores = async () => {
  loading.value = true
  try {
    const params = {}
    if (filters.value.city) params.city = filters.value.city
    if (filters.value.district) params.district = filters.value.district
    if (filters.value.product_name) params.product_name = filters.value.product_name

    const res = await request.get('/stores/search', { params })
    let list = Array.isArray(res) ? res : (Array.isArray(res?.stores) ? res.stores : [])

    if (filters.value.categoryGroup && list.length) {
      const checks = await Promise.all(
        list.map((s) => storeHasMatchingCategory(s.store_id, filters.value.categoryGroup))
      )
      list = list.filter((_, idx) => checks[idx])
    }

    stores.value = list
  } catch {
    stores.value = []
  } finally {
    loading.value = false
  }
}

onMounted(fetchStores)
</script>

<style scoped>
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