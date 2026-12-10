<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>账号审批</h1>
        <p>新注册账号默认待审批；审批时分配学生 / 辅导员 / 办事员 / 管理员角色，分配后立即生效。</p>
      </div>
      <el-button text type="primary" @click="reload">刷新</el-button>
    </div>

    <div class="card">
      <el-tabs v-model="tab" @tab-change="onTabChange">
        <!-- 待审批 -->
        <el-tab-pane :label="`待审批（${pending.length}）`" name="pending">
          <el-table v-loading="loading" :data="pending">
            <el-table-column prop="username" label="账号" width="140" />
            <el-table-column prop="name" label="姓名" width="110" />
            <el-table-column prop="dept" label="院系 / 部门" min-width="140" />
            <el-table-column prop="createdAt" label="注册时间" width="170" />
            <el-table-column label="分配角色" width="140">
              <template #default="{ row }">
                <el-select v-model="row._role" size="small" style="width: 110px">
                  <el-option v-for="r in roles" :key="r" :label="r" :value="r" />
                </el-select>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="160" fixed="right">
              <template #default="{ row }">
                <el-button type="primary" size="small" @click="approve(row)">通过</el-button>
                <el-button type="danger" size="small" plain @click="reject(row)">驳回</el-button>
              </template>
            </el-table-column>
            <template #empty><div class="empty">没有待审批的账号</div></template>
          </el-table>
        </el-tab-pane>

        <!-- 全部账号 -->
        <el-tab-pane label="全部账号" name="all">
          <el-table v-loading="loading" :data="users">
            <el-table-column prop="username" label="账号" width="140" />
            <el-table-column prop="name" label="姓名" width="110" />
            <el-table-column prop="dept" label="院系 / 部门" min-width="140" />
            <el-table-column label="角色" width="150">
              <template #default="{ row }">
                <el-select
                  :model-value="row.role"
                  size="small"
                  style="width: 110px"
                  :disabled="row.status !== 'active'"
                  @change="(value) => changeRole(row, value)"
                >
                  <el-option v-for="r in roles" :key="r" :label="r" :value="r" />
                </el-select>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag :type="statusType(row.status)" size="small">{{ statusText(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="lastLoginAt" label="最近登录" width="170" />
            <el-table-column prop="createdAt" label="创建时间" width="170" />
            <template #empty><div class="empty">暂无账号</div></template>
          </el-table>
        </el-tab-pane>

        <!-- 找回密码 -->
        <el-tab-pane :label="`找回密码（${requests.length}）`" name="requests">
          <el-table v-loading="loading" :data="requests">
            <el-table-column prop="username" label="账号" width="140" />
            <el-table-column prop="note" label="补充说明" min-width="220" show-overflow-tooltip />
            <el-table-column prop="created_at" label="申请时间" width="180" />
            <el-table-column label="操作" width="200" fixed="right">
              <template #default="{ row }">
                <el-button type="primary" size="small" @click="resetPassword(row)">重置密码</el-button>
                <el-button size="small" plain @click="rejectRequest(row)">驳回</el-button>
              </template>
            </el-table-column>
            <template #empty><div class="empty">没有待处理的找回申请</div></template>
          </el-table>
        </el-tab-pane>

        <!-- 登录审计 -->
        <el-tab-pane label="登录审计" name="audit">
          <el-table v-loading="loading" :data="events">
            <el-table-column prop="created_at" label="时间" width="180" />
            <el-table-column prop="username" label="账号" width="140" />
            <el-table-column prop="role" label="角色" width="100" />
            <el-table-column label="结果" width="90">
              <template #default="{ row }">
                <el-tag :type="row.success ? 'success' : 'danger'" size="small">
                  {{ row.success ? '成功' : '失败' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="reason" label="说明" min-width="160" />
            <el-table-column prop="ip" label="来源 IP" width="140" />
            <template #empty><div class="empty">暂无登录记录</div></template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  approveUser,
  changeUserRole,
  getRoles,
  listRequests,
  listUsers,
  loginEvents,
  rejectUser,
  resolveRequest
} from '@/api'

const tab = ref('pending')
const roles = ref(['学生', '辅导员', '办事员', '管理员'])
const loading = ref(false)
const pending = ref([])
const users = ref([])
const requests = ref([])
const events = ref([])

function statusType(status) {
  return { active: 'success', pending: 'warning', rejected: 'danger' }[status] || 'info'
}

function statusText(status) {
  return { active: '正常', pending: '待审批', rejected: '已驳回' }[status] || status
}

async function loadPending() {
  loading.value = true
  try {
    const data = await listUsers({ status: 'pending' })
    pending.value = (data || []).map((u) => ({ ...u, _role: '学生' }))
  } finally {
    loading.value = false
  }
}

async function loadUsers() {
  loading.value = true
  try {
    users.value = (await listUsers()) || []
  } finally {
    loading.value = false
  }
}

async function loadRequests() {
  loading.value = true
  try {
    requests.value = (await listRequests()) || []
  } finally {
    loading.value = false
  }
}

async function loadEvents() {
  loading.value = true
  try {
    events.value = (await loginEvents(50)) || []
  } finally {
    loading.value = false
  }
}

function onTabChange(name) {
  if (name === 'pending') loadPending()
  else if (name === 'all') loadUsers()
  else if (name === 'requests') loadRequests()
  else if (name === 'audit') loadEvents()
}

function reload() {
  onTabChange(tab.value)
}

async function approve(row) {
  try {
    await approveUser(row.username, row._role)
    ElMessage.success(`已通过 ${row.username}，角色：${row._role}`)
    loadPending()
  } catch {
    // 拦截器已提示
  }
}

async function reject(row) {
  try {
    const result = await ElMessageBox.prompt(
      `确认驳回账号「${row.username}」的注册申请？可填写原因：`,
      '驳回申请',
      {
        confirmButtonText: '驳回',
        cancelButtonText: '取消',
        inputPlaceholder: '原因（可选）',
        inputValidator: () => true
      }
    )
    await rejectUser(row.username, result.value || '')
    ElMessage.success('已驳回')
    loadPending()
  } catch {
    // 取消或接口错误
  }
}

async function changeRole(row, role) {
  try {
    await changeUserRole(row.username, role)
    row.role = role
    ElMessage.success(`已将 ${row.username} 的角色改为 ${role}`)
  } catch {
    // 拦截器已提示
  }
}

async function resetPassword(row) {
  try {
    const data = await resolveRequest(row.id, 'reset')
    await ElMessageBox.alert(
      `账号 ${data.username} 的临时密码为：${data.password}\n请通过线下可靠渠道告知本人，登录后请立即修改。`,
      '重置成功',
      { confirmButtonText: '我已记下' }
    )
    loadRequests()
  } catch {
    // 拦截器已提示
  }
}

async function rejectRequest(row) {
  try {
    await resolveRequest(row.id, 'reject')
    ElMessage.success('已驳回该申请')
    loadRequests()
  } catch {
    // 拦截器已提示
  }
}

onMounted(async () => {
  try {
    const data = await getRoles()
    if (Array.isArray(data) && data.length) roles.value = data
  } catch {
    // 使用默认角色列表
  }
  loadPending()
})
</script>

<style scoped>
:deep(.el-tabs__header) {
  margin-bottom: 8px;
}
</style>
