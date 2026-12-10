<template>
  <AuthShell title="登录" subtitle="使用校园账号进入办事通，按角色进入对应工作台">
    <el-form
      ref="formRef"
      :model="form"
      :rules="rules"
      label-position="top"
      size="large"
      @keyup.enter="submit"
    >
      <el-form-item label="账号" prop="username">
        <el-input v-model="form.username" placeholder="请输入账号" prefix-icon="User" />
      </el-form-item>
      <el-form-item label="密码" prop="password">
        <el-input
          v-model="form.password"
          type="password"
          placeholder="请输入密码"
          prefix-icon="Lock"
          show-password
        />
      </el-form-item>
      <el-form-item>
        <el-checkbox v-model="remember">记住账号</el-checkbox>
      </el-form-item>
      <el-button class="submit-btn" type="primary" :loading="loading" @click="submit">
        {{ loading ? '登录中…' : '进入办事通' }}
      </el-button>
    </el-form>

    <div class="demo">
      <p>演示账号（密码均为 123456）</p>
      <div class="chips">
        <span
          v-for="account in demoAccounts"
          :key="account.username"
          class="chip"
          @click="fill(account)"
        >
          {{ account.label }} · {{ account.username }}
        </span>
      </div>
    </div>

    <template #footer>
      <span>还没有账号？<span class="link" @click="router.push('/register')">立即注册</span></span>
      <span class="link" @click="router.push('/forgot')">忘记密码</span>
    </template>
  </AuthShell>
</template>

<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import AuthShell from '@/components/AuthShell.vue'
import { useUserStore } from '@/store/user'
import {
  getRememberedAccount,
  setRememberedAccount,
  clearRememberedAccount
} from '@/utils/auth'

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()

const formRef = ref()
const loading = ref(false)
const remembered = getRememberedAccount()
const remember = ref(!!remembered)
const form = ref({ username: remembered, password: '' })

const rules = {
  username: [{ required: true, message: '请输入账号', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }]
}

const demoAccounts = [
  { label: '学生', username: 'student' },
  { label: '辅导员', username: 'counselor01' },
  { label: '办事员', username: 'staff01' },
  { label: '管理员', username: 'admin' }
]

function fill(account) {
  form.value.username = account.username
  form.value.password = '123456'
}

function submit() {
  if (loading.value) return
  formRef.value.validate(async (valid) => {
    if (!valid) return
    loading.value = true
    try {
      await userStore.doLogin(form.value.username.trim(), form.value.password)
      if (remember.value) {
        setRememberedAccount(form.value.username.trim())
      } else {
        clearRememberedAccount()
      }
      ElMessage.success('登录成功，欢迎回来')
      router.push(route.query.redirect || '/dashboard')
    } catch {
      // 错误已由拦截器提示
    } finally {
      loading.value = false
    }
  })
}
</script>

<style scoped>
.demo {
  margin-top: 20px;
  padding: 14px 16px;
  border: 1px dashed var(--line-strong);
  border-radius: 12px;
  background: rgba(56, 189, 248, 0.05);
}

.demo p {
  margin: 0 0 10px;
  font-size: 12px;
  color: var(--ink-3);
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.chip {
  padding: 4px 11px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--line);
  font-size: 12px;
  color: var(--ink-2);
  cursor: pointer;
  transition: all 0.15s ease;
}

.chip:hover {
  border-color: rgba(56, 189, 248, 0.5);
  color: var(--accent);
}
</style>
