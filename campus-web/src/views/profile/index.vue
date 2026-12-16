<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>个人中心</h1>
        <p>账号信息、角色权限与安全设置。</p>
      </div>
    </div>

    <div class="profile-grid" :style="{ '--role-accent': access.accent }">
      <section v-if="userStore.presenting" class="card">
        <h2>匿名演示</h2><p>已隐藏账户资料和头像。</p>
        <el-button @click="userStore.togglePresentation()">退出匿名演示</el-button>
      </section>
      <section v-else class="card profile-card">
        <div class="avatar-box">
          <img v-if="profile.avatar" :src="profile.avatar" class="avatar-xl avatar-img" alt="头像" />
          <div v-else class="avatar-xl">{{ initial }}</div>
          <button class="avatar-edit" :disabled="uploading" @click="pickAvatar">
            <el-icon><Camera /></el-icon>
          </button>
          <input
            ref="avatarInput"
            type="file"
            accept="image/*"
            class="avatar-input"
            @change="onAvatar"
          />
        </div>
        <h2>{{ profile.name || '校园用户' }}</h2>
        <p class="username">@{{ profile.username }}</p>
        <span class="tag cyan">{{ profile.role }}</span>

        <div class="profile-meta">
          <div>
            <span>院系 / 部门</span>
            <strong>{{ profile.dept || '—' }}</strong>
          </div>
          <div>
            <span>账号状态</span>
            <strong>{{ statusText }}</strong>
          </div>
          <div>
            <span>创建时间</span>
            <strong>{{ profile.createdAt || '—' }}</strong>
          </div>
          <div>
            <span>最近登录</span>
            <strong>{{ profile.lastLoginAt || '—' }}</strong>
          </div>
        </div>

        <div class="profile-actions">
          <el-button type="primary" @click="router.push('/dashboard')">返回工作台</el-button>
          <el-button @click="logout">退出登录</el-button>
        </div>
      </section>

      <div class="profile-main">
        <section v-if="userStore.isStudent" class="card">
          <div class="card-title"><h2>我的办事档案</h2>
            <el-button @click="openDrafts">草稿箱</el-button>
          </div>
          <router-link to="/applications">查看申请和流转记录 →</router-link>
          <p>收藏的指南</p>
          <router-link v-for="title in userStore.preferences.stars" :key="title" class="module-chip"
            :to="{ path: '/knowledge', query: { guide: title } }">{{ title }}</router-link>
          <router-link v-if="!userStore.preferences.stars.length" to="/knowledge">去办事指南收藏常用事项 →</router-link>
          <h3>本站消息偏好</h3>
          <p v-for="[key,label] in preferenceLabels" :key="key">
            <el-switch :model-value="userStore.preferences[key]" @change="v => userStore.setPreference(key,v)" /> {{ label }}
          </p>
          <small>收藏、偏好和已读状态仅保存在当前浏览器。仅提醒已核实日期的政策。</small>
        </section>
        <section class="card">
          <div class="card-title">
            <h2>我的角色与权限</h2>
            <span class="tag gray">数据范围 · {{ access.scope }}</span>
          </div>

          <div class="module-list">
            <span v-for="m in access.modules" :key="m" class="module-chip">{{ m }}</span>
          </div>

          <div class="perm-list">
            <div v-for="p in access.permissions" :key="p.key" class="perm-row">
              <code>{{ p.key }}</code>
              <strong>{{ p.label }}</strong>
              <span>{{ p.scope }}</span>
            </div>
            <p v-if="!access.permissions.length" class="muted no-perm">
              无额外管理权限，仅可发起事项并查看本人记录。
            </p>
          </div>
        </section>

        <section class="card">
          <div class="card-title"><h2>可执行动作</h2></div>
          <ul class="action-list">
            <li v-for="a in access.actions" :key="a">{{ a }}</li>
          </ul>
        </section>

        <section class="card">
          <div class="card-title"><h2>修改密码</h2></div>
          <el-form
            ref="formRef"
            :model="form"
            :rules="rules"
            label-position="top"
            class="password-form"
          >
            <el-form-item label="当前密码" prop="oldPassword">
              <el-input v-model="form.oldPassword" type="password" show-password />
            </el-form-item>
            <el-form-item label="新密码" prop="newPassword">
              <el-input v-model="form.newPassword" type="password" show-password />
            </el-form-item>
            <el-form-item label="确认新密码" prop="confirm">
              <el-input v-model="form.confirm" type="password" show-password />
            </el-form-item>
            <el-button type="primary" :loading="saving" @click="submitPassword">
              更新密码
            </el-button>
            <span class="muted pwd-tip">修改成功后需要重新登录。</span>
          </el-form>
        </section>
      </div>
    </div>
  </div>
</template>

<script setup>
const openDrafts = () => window.dispatchEvent(new Event('campus-drafts'))
const preferenceLabels = [['applications','申请进度'],['tickets','报修进度'],['drafts','草稿到期前 24 小时提醒'],['policies','政策截止提醒']]
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { changePassword, me, uploadAvatar } from '@/api'
import { useUserStore } from '@/store/user'
import { setUser } from '@/utils/auth'
import { ROLE_ACCESS } from '@/constants/access'

const router = useRouter()
const userStore = useUserStore()

const profile = ref({ ...(userStore.user || {}) })
const access = computed(() => ROLE_ACCESS[profile.value.role] || ROLE_ACCESS['学生'])
const initial = computed(() => (profile.value.name || '用').slice(0, 1))

const statusText = computed(() => {
  return {
    active: '正常',
    pending: '待审批',
    rejected: '已驳回'
  }[profile.value.status] || '正常'
})

const formRef = ref()
const saving = ref(false)
const uploading = ref(false)
const avatarInput = ref()
const form = ref({ oldPassword: '', newPassword: '', confirm: '' })

const rules = {
  oldPassword: [{ required: true, message: '请输入当前密码', trigger: 'blur' }],
  newPassword: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 6, max: 64, message: '新密码需为 6-64 位', trigger: 'blur' }
  ],
  confirm: [
    { required: true, message: '请再次输入新密码', trigger: 'blur' },
    {
      validator: (rule, value, callback) =>
        value === form.value.newPassword
          ? callback()
          : callback(new Error('两次输入的密码不一致')),
      trigger: 'blur'
    }
  ]
}

async function load() {
  try {
    const data = await me()
    if (data?.user) {
      profile.value = data.user
      userStore.user = data.user
      setUser(data.user)
    }
  } catch {
    // 使用本地登录信息兜底
  }
}

function applyUser(updated) {
  if (!updated) return
  profile.value = updated
  userStore.user = updated
  setUser(updated)
}

function pickAvatar() {
  avatarInput.value?.click()
}

async function onAvatar(event) {
  const file = event.target.files?.[0]
  if (!file) return
  if (file.size > 8 * 1024 * 1024) {
    ElMessage.warning('头像图片请小于 8 MB')
    event.target.value = ''
    return
  }
  uploading.value = true
  try {
    const dataUrl = await fileToAvatarJpeg(file)
    const updated = await uploadAvatar({ dataB64: dataUrl })
    applyUser(updated)
    ElMessage.success('头像已更新')
  } catch (err) {
    if (err?.message === 'decode') {
      ElMessage.warning('无法识别这张图片，请换一张 JPG、PNG 或 WebP')
    }
    // 接口错误已由拦截器提示
  } finally {
    uploading.value = false
    event.target.value = ''
  }
}

/** 浏览器端统一转成 256×256 JPEG，兼容 WebP / GIF / 扩展名与实际格式不一致的图片 */
async function fileToAvatarJpeg(file) {
  const url = URL.createObjectURL(file)
  try {
    const img = await loadImage(url)
    const side = Math.min(img.naturalWidth, img.naturalHeight)
    if (!side) throw new Error('decode')
    const canvas = document.createElement('canvas')
    canvas.width = 256
    canvas.height = 256
    const ctx = canvas.getContext('2d')
    ctx.fillStyle = '#ffffff'
    ctx.fillRect(0, 0, 256, 256)
    ctx.drawImage(
      img,
      (img.naturalWidth - side) / 2,
      (img.naturalHeight - side) / 2,
      side,
      side,
      0,
      0,
      256,
      256
    )
    return canvas.toDataURL('image/jpeg', 0.9)
  } catch {
    throw new Error('decode')
  } finally {
    URL.revokeObjectURL(url)
  }
}

function loadImage(src) {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => resolve(img)
    img.onerror = reject
    img.src = src
  })
}

function submitPassword() {
  formRef.value.validate(async (valid) => {
    if (!valid || saving.value) return
    saving.value = true
    try {
      await changePassword({
        oldPassword: form.value.oldPassword,
        newPassword: form.value.newPassword
      })
      ElMessage.success('密码已修改，请重新登录')
      await userStore.doLogout()
      router.push('/login')
    } catch {
      // 拦截器已提示
    } finally {
      saving.value = false
    }
  })
}

async function logout() {
  await userStore.doLogout()
  router.push('/login')
}

onMounted(load)
</script>

<style scoped>
.profile-grid {
  display: grid;
  grid-template-columns: minmax(240px, 300px) minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.profile-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 28px 22px;
}

.avatar-box {
  position: relative;
  width: 84px;
  height: 84px;
  flex-shrink: 0;
}

.avatar-xl {
  width: 84px;
  height: 84px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 32px;
  font-weight: 700;
  color: #ffffff;
  background: var(--role-accent);
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.12);
  overflow: hidden;
}

.avatar-img {
  display: block;
  object-fit: cover;
}

.avatar-edit {
  position: absolute;
  right: -2px;
  bottom: -2px;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  border: 3px solid #ffffff;
  background: var(--role-accent);
  color: #ffffff;
  font-size: 13px;
  cursor: pointer;
  transition: transform 0.15s ease, opacity 0.15s ease;
}

.avatar-edit:hover {
  transform: scale(1.06);
}

.avatar-edit:disabled {
  opacity: 0.6;
  cursor: wait;
}

.avatar-input {
  display: none;
}

.profile-card h2 {
  margin: 16px 0 2px;
  font-size: 20px;
}

.username {
  margin: 0 0 10px;
  font-size: 12.5px;
  color: var(--ink-4);
  font-family: 'JetBrains Mono', Consolas, monospace;
}

.profile-meta {
  width: 100%;
  margin-top: 22px;
  border-top: 1px solid var(--line);
}

.profile-meta div {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 11px 2px;
  border-bottom: 1px solid var(--line);
}

.profile-meta span {
  font-size: 12px;
  color: var(--ink-4);
}

.profile-meta strong {
  font-size: 12.5px;
  color: var(--ink-2);
  font-weight: 500;
  text-align: right;
}

.profile-actions {
  display: flex;
  gap: 10px;
  margin-top: 22px;
  flex-wrap: wrap;
  justify-content: center;
}

.profile-main {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.profile-main .card + .card {
  margin-top: 0;
}

.module-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.module-chip {
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 12px;
  color: var(--ink-2);
  background: #f8fafc;
  border: 1px solid var(--line);
}

.perm-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px dashed var(--line-strong);
}

.perm-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 10px;
  background: #ffffff;
  border: 1px solid var(--line);
  flex-wrap: wrap;
}

.perm-row code {
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 11px;
  color: var(--accent);
  background: var(--accent-soft);
  padding: 2px 7px;
  border-radius: 6px;
}

.perm-row strong {
  font-size: 12.5px;
  color: var(--ink-1);
}

.perm-row span {
  margin-left: auto;
  font-size: 11.5px;
  color: var(--ink-4);
}

.no-perm {
  margin: 0;
}

.action-list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 10px;
}

.action-list li {
  padding: 10px 12px;
  border-radius: 10px;
  background: #f8fafc;
  border: 1px solid var(--line);
  font-size: 12.5px;
  color: var(--ink-2);
}

.password-form {
  max-width: 420px;
}

.pwd-tip {
  margin-left: 12px;
  font-size: 12px;
}

@media (max-width: 860px) {
  .profile-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .pwd-tip {
    display: block;
    margin: 10px 0 0;
  }
}
</style>
