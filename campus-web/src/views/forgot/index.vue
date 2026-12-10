<template>
  <AuthShell title="找回密码" subtitle="提交申请后，管理员会为你重置并告知临时密码">
    <el-result
      v-if="done"
      icon="success"
      title="申请已提交"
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
        <el-input v-model="form.username" placeholder="请输入需要找回的账号" prefix-icon="User" />
      </el-form-item>
      <el-form-item label="补充说明" prop="note">
        <el-input
          v-model="form.note"
          type="textarea"
          :rows="3"
          maxlength="300"
          show-word-limit
          placeholder="例如：我是信息工程学院 2024 级学生，手机号 138…（选填）"
        />
      </el-form-item>
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="为保护账号安全，无论账号是否存在，页面都会返回同样的提示。"
        style="margin-bottom: 14px"
      />
      <el-button class="submit-btn" type="primary" :loading="loading" @click="submit">
        {{ loading ? '提交中…' : '提交申请' }}
      </el-button>
    </el-form>

    <template #footer>
      <span>想起密码了？<span class="link" @click="router.push('/login')">返回登录</span></span>
      <span class="link" @click="router.push('/register')">注册新账号</span>
    </template>
  </AuthShell>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import AuthShell from '@/components/AuthShell.vue'
import { forgot } from '@/api'

const router = useRouter()
const formRef = ref()
const loading = ref(false)
const done = ref(false)
const message = ref('')

const form = ref({ username: '', note: '' })

const rules = {
  username: [{ required: true, message: '请输入账号', trigger: 'blur' }]
}

function submit() {
  if (loading.value) return
  formRef.value.validate(async (valid) => {
    if (!valid) return
    loading.value = true
    try {
      await forgot({
        username: form.value.username.trim(),
        note: form.value.note.trim()
      })
      message.value = '如果账号存在，重置申请已提交，请联系管理员处理。'
      done.value = true
    } catch {
      // 错误已由拦截器提示
    } finally {
      loading.value = false
    }
  })
}
</script>
