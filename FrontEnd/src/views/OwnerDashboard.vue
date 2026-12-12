<template>
  <el-card>
    <template #header>
      <div class="header-row">
        <div style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap">
          <span style="font-weight: bold">🏪 店長菜單管理｜選擇店鋪：</span>
          <el-select
            v-model="storeId"
            placeholder="請選擇要管理的店家"
            style="width: 280px"
            @change="fetchMyProducts"
          >
            <el-option
              v-for="s in storeList"
              :key="s.store_id"
              :label="`#${s.store_id} ${s.brand_name} - ${s.store_name}`"
              :value="s.store_id"
            />
          </el-select>
        </div>
        <el-button type="primary" :disabled="!storeId" @click="openDialog()">＋ 新增飲品</el-button>
      </div>
    </template>

    <el-table :data="myProducts" border stripe empty-text="此店家尚無飲品菜單">
      <el-table-column prop="product_id" label="ID" width="80" />
      <el-table-column prop="product_name" label="飲品名稱" min-width="180" />
      <el-table-column label="分類" width="180">
        <template #default="{ row }">
          <el-tag
            v-for="c in (row.categories || [])"
            :key="c"
            size="small"
            style="margin-right: 4px"
          >
            {{ c }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="sell_price" label="價格 (NT$)" width="130" sortable>
        <template #default="{ row }">${{ row.sell_price }}</template>
      </el-table-column>
      <el-table-column label="販售狀態" width="120">
        <template #default="{ row }">
          <el-tag :type="row.is_available !== false ? 'success' : 'info'">
            {{ row.is_available !== false ? '上架中' : '已下架' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="160">
        <template #default="{ row }">
          <el-button size="small" type="primary" plain @click="openDialog(row)">修改價格 / 狀態</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="form.product_id ? '修改飲品價格與狀態' : '新增飲品'" width="440px">
      <el-form :model="form" label-width="95px">
        <el-form-item label="飲品名稱">
          <el-input
            v-model="form.product_name"
            :disabled="!!form.product_id"
            placeholder="例如：鶴頂那堤"
          />
        </el-form-item>
        <el-form-item label="價格 (NT$)">
          <el-input-number v-model="form.sell_price" :min="0" />
        </el-form-item>
        <el-form-item label="分類標籤" v-if="!form.product_id">
          <el-select
            v-model="form.categories"
            multiple
            placeholder="請選擇固定分類"
            style="width: 100%"
          >
            <el-option v-for="c in FIXED_CATEGORIES" :key="c" :label="c" :value="c" />
          </el-select>
        </el-form-item>
        <el-form-item label="上架狀態">
          <el-switch v-model="form.is_available" active-text="上架中" inactive-text="已下架" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveProduct">儲存變更</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import request from '../api/request'
import { useUserStore } from '../stores/user'

const FIXED_CATEGORIES = ['純茶', '奶類', '調飲', '果茶', '其他']

const userStore = useUserStore()
const currentUserId = computed(() => userStore.userInfo?.user_id || '')

const storeList = ref([])
const storeId = ref(null)
const myProducts = ref([])
const dialogVisible = ref(false)
const saving = ref(false)

const form = ref({
  product_id: null,
  product_name: '',
  sell_price: 50,
  categories: [],
  is_available: true
})

const fetchStores = async () => {
  try {
    const res = await request.get('/stores/search')
    const list = Array.isArray(res) ? res : (res?.stores || [])
    const ownedStores = currentUserId.value
      ? list.filter((s) => s.owner_id === currentUserId.value)
      : []

    storeList.value = ownedStores
    if (ownedStores.length) {
      if (!ownedStores.some((s) => s.store_id === storeId.value)) {
        storeId.value = ownedStores[0].store_id
      }
      await fetchMyProducts()
    } else {
      storeId.value = null
      myProducts.value = []
    }
  } catch {
    storeList.value = []
    storeId.value = null
    myProducts.value = []
  }
}

const fetchMyProducts = async () => {
  if (!storeId.value) return
  try {
    const res = await request.get(`/stores/${storeId.value}/menu`)
    myProducts.value = Array.isArray(res) ? res : (res?.menu || res?.products || [])
  } catch {
    myProducts.value = []
  }
}

const openDialog = (row = null) => {
  form.value = row
    ? {
        product_id: row.product_id,
        product_name: row.product_name,
        sell_price: Number(row.sell_price) || 0,
        categories: row.categories || [],
        is_available: row.is_available !== false
      }
    : { product_id: null, product_name: '', sell_price: 50, categories: [], is_available: true }
  dialogVisible.value = true
}

const saveProduct = async () => {
  if (!form.value.product_id && !form.value.product_name.trim()) {
    return ElMessage.warning('請輸入飲品名稱')
  }
  saving.value = true
  try {
    if (form.value.product_id) {
      await request.patch(`/stores/${storeId.value}/products/${form.value.product_id}`, {
        sell_price: form.value.sell_price,
        is_available: form.value.is_available
      })
    } else {
      await request.post(`/stores/${storeId.value}/products`, {
        product_name: form.value.product_name.trim(),
        sell_price: form.value.sell_price,
        categories: form.value.categories,
        is_available: form.value.is_available
      })
    }
    ElMessage.success('菜單儲存成功！')
    dialogVisible.value = false
    await fetchMyProducts()
  } catch (err) {
    if (err?.response?.status === 403) {
      ElMessage.error('無權限修改此店家（您必須是該店鋪的擁有者）')
    }
  } finally {
    saving.value = false
  }
}

onMounted(fetchStores)
</script>

<style scoped>
.header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}
</style>