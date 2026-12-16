<template>
  <section class="policies">
    <header>
      <h2>我的可申请项目</h2>
      <router-link :to="all">{{ report ? '重新核对' : '填写条件' }} →</router-link>
    </header>
    <template v-if="report">
      <p><TypewriterText :text="report.next" /></p>
      <p v-for="line in report.conflicts" :key="line" class="warning"><TypewriterText quiet :text="line" /></p>
      <details v-for="(item, i) in report.items" :key="item.name" :open="i === 0">
        <summary>{{ item.name }} <span :class="item.status">{{ labels[item.status] }}</span></summary>
        <p v-if="item.missing.length">待补充 · <TypewriterText quiet :text="item.missing.join('、')" /></p>
        <p v-if="item.materials.length">材料 · <TypewriterText quiet :text="item.materials.join('、')" /></p>
        <p><TypewriterText quiet :text="item.deadline" /></p>
        <p>依据 · {{ item.source }}</p>
        <el-button v-if="item.apply" size="small" type="primary" plain :loading="opening" @click="open(item)">填写申请</el-button>
        <router-link :to="{ path: '/decision', query: { topic: item.topic } }">核对条件 →</router-link>
      </details>
      <footer>
        <span>仅供预审，办理时间以当年通知为准。刷新后清除。</span>
        <el-button text size="small" @click="user.recommendations = null">移除推荐</el-button>
      </footer>
    </template>
    <p v-else>自愿填写已知条件，查看奖助、转专业和毕业等项目的材料与办理时间。
      <router-link :to="{ path: '/decision', query: { ...all.query, review: '1' } }">材料预审 →</router-link>
    </p>
    <ApplyDialog v-model="visible" :service="service" :initial="initial" @submitted="router.push(receipt($event))" />
  </section>
</template>

<script setup>
import { receipt } from '@/utils/applicationForm'
import TypewriterText from '@/components/TypewriterText.vue'
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { listServices } from '@/api'
import { useUserStore } from '@/store/user'
import ApplyDialog from '@/components/ApplyDialog.vue'
const user = useUserStore()
const router = useRouter()
const report = computed(() => user.recommendations)
const labels = { eligible: '初步符合', need_info: '需补充', blocked: '未达条件' }
const all = { path: '/decision', query: { topic: '全部项目' } }
const service = ref()
const visible = ref(false)
const opening = ref(false)
const initial = ref()
async function open(item) {
  opening.value = true
  try {
    const services = await listServices()
    service.value = services.find(s => s.name === '奖助学金申请' &&
      s.fields?.some(f => f.key === 'award' && f.options?.includes(item.name)))
    if (!service.value) return ElMessage.info('暂未开放对应表单，请咨询学工部门')
    initial.value = { award: item.name }
    visible.value = true
  } catch { /* 请求失败已提示 */ }
  finally { opening.value = false }
}
</script>

<style scoped>
.policies { color: #526787; font-size: 13px; line-height: 1.65; }
header, footer { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px; }
h2 { margin: 0; font-size: 16px; color: #172544; }
a { color: #285fc8; }
p { margin: 7px 0 0; }
details { margin-top: 10px; border-top: 1px solid #e6edf9; padding-top: 10px; }
summary { color: #1a2e4d; cursor: pointer; font-weight: 600; }
summary span { float: right; font-weight: 500; color: #83510d; }
.eligible { color: #08765c; }
.blocked { color: #98423c; }
details a { display: inline-block; margin: 8px 12px; }
footer { font-size: 12px; margin-top: 8px; }
.warning { color: #8f4b08; }
</style>
