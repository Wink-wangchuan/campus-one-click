<template>
  <AuthShell title="注册账号" subtitle="提交后需管理员审批并分配角色，审批通过才能登录">
    <el-result
      v-if="done"
      icon="success"
      title="注册已提交"
      :sub-title="message"
    >
      <template #extra>
        <el-button type="primary" @click="router.push('/login')">返回登录</el-button>
      </template>
    </el-result>

    <el-form
      v-else
      ref="formRef"
      :model="form"
      :rules="rules"
      label-position="top"
      size="large"
      @keyup.enter="submit"
    >
      <el-form-item label="账号" prop="username">
        <el-input v-model="form.username" placeholder="4-32 位字母、数字、下划线或点" prefix-icon="User" />
      </el-form-item>
      <el-form-item label="姓名" prop="name">
        <el-input v-model="form.name" placeholder="请输入真实姓名" prefix-icon="Postcard" />
      </el-form-item>
      <el-form-item label="院系 / 部门" prop="dept">
        <el-input v-model="form.dept" placeholder="例如：信息工程学院（选填）" prefix-icon="OfficeBuilding" />
      </el-form-item>
      <el-form-item label="密码" prop="password">
        <el-input
          v-model="form.password"
          type="password"
          placeholder="至少 6 位"
          prefix-icon="Lock"
          show-password
        />
      </el-form-item>
      <el-form-item label="确认密码" prop="confirm">
        <el-input
          v-model="form.confirm"
          type="password"
          placeholder="请再次输入密码"
          prefix-icon="Lock"
          show-password
        />
      </el-form-item>
      <el-button class="submit-btn" type="primary" :loading="loading" @click="submit">
        {{ loading ? '提交中…' : '提交注册' }}
      </el-button>
    </el-form>

    <template #footer>
      <span>已有账号？<span class="link" @click="router.push('/login')">返回登录</span></span>
      <span class="link" @click="router.push('/forgot')">忘记密码</span>
    </template>
  </AuthShell>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import AuthShell from '@/components/AuthShell.vue'
import { register } from '@/api'

const router = useRouter()
const formRef = ref()
const loading = ref(false)
const done = ref(false)
const message = ref('')

const form = ref({ username: '', name: '', dept: '', password: '', confirm: '' })

const validateConfirm = (rule, value, callback) => {
  if (value !== form.value.password) {
    callback(new Error('两次输入的密码不一致'))
  } else {
    callback()
  }
}

const rules = {
  username: [
    { required: true, message: '请输入账号', trigger: 'blur' },
    {
      pattern: /^[A-Za-z0-9_.-]{4,32}$/,
      message: '账号需为 4-32 位字母、数字、下划线或点',
      trigger: 'blur'
    }
  ],
  name: [{ required: true, message: '请输入姓名', trigger: 'blur' }],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, max: 64, message: '密码需为 6-64 位', trigger: 'blur' }
  ],
  confirm: [
    { required: true, message: '请再次输入密码', trigger: 'blur' },
    { validator: validateConfirm, trigger: 'blur' }
  ]
}

function submit() {
  if (loading.value) return
  formRef.value.validate(async (valid) => {
    if (!valid) return
    loading.value = true
    try {
      // 注册接口成功时 data 为空，提示语在 message 中；这里用固定文案兜底
      await register({
        username: form.value.username.trim(),
        name: form.value.name.trim(),
        dept: form.value.dept.trim(),
        password: form.value.password
      })
      message.value = '管理员审批并分配角色后即可登录，请耐心等待。'
      done.value = true
    } catch {
      // 错误已由拦截器提示
    } finally {
      loading.value = false
    }
  })
}
</script>
