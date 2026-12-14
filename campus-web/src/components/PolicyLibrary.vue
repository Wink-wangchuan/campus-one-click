<template>
  <section class="card registry">
    <header><h2>{{ admin ? '政策版本与一致性' : '政策与材料清单' }}</h2>
      <span v-if="admin">校内规则、指南与表单逐项核对</span>
      <button v-else @click="expanded = !expanded">{{ expanded ? '收起' : '展开 ' + rows.length + ' 个项目' }}</button>
    </header>
    <p v-if="failed">版本信息暂时不可用，请咨询办理部门。</p>
    <template v-if="admin || expanded">
      <p>预审按项目规则执行。归档日期仅表示录入时间，正式申报以当年通知为准。</p>
      <details v-for="row in rows" :key="row.id">
        <summary>{{ row.name }}
          <span v-if="admin" :class="{ issue: gaps(row).length }">{{ gaps(row).join('、') || '本地一致' }} · 云端{{ row.cloud }}</span>
          <span v-else>{{ row.checked ? '已核验 ' + row.checked : '待核验当年通知' }}</span>
        </summary>
        <p v-if="row.notice">{{ row.notice }} · {{ row.opens }} 至 {{ row.closes }}</p>
        <p>{{ row.scope }} · {{ row.deadline }}</p>
        <p>准备材料 · {{ row.materials.join('、') }}</p>
        <p>依据 · {{ row.source }}</p>
        <router-link v-if="!admin && user.isStudent" :to="{ path: '/decision', query: { topic: topics[row.id] || row.name } }">核对我的条件 →</router-link>
        <template v-if="admin">
          <p>当前版本 {{ row.version }} · 通知核验 {{ row.checked || '待核验' }} · 云端登记 {{ row.cloud_checked || '无记录' }}</p>
          <details v-for="h in row.history" :key="h.recorded + h.version">
            <summary>{{ h.recorded }} · {{ h.note }}</summary>
            <p>{{ h.version }} · {{ h.rule.amount }}</p>
            <p>{{ h.rule.conditions.map(c => c.desc).join('、') }}</p>
            <p>{{ h.rule.materials.join('、') }}</p>
          </details>
        </template>
      </details>
    </template>
  </section>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import { aiPolicies, listServices } from '@/api'
import { useUserStore } from '@/store/user'
const props = defineProps({ admin: Boolean })
const user = useUserStore()
const expanded = ref(false)
const rows = ref([])
const failed = ref(false)
const templates = ref([])
const topics = { P4: '助学贷款', P5: '转专业', P6: '毕业' }
function gaps(row) {
  const items = Object.entries(row.checks).filter(([,ok]) => !ok).map(([k]) => k + '待检查')
  if (['P1','P2','P3'].includes(row.id)) {
    const labels = templates.value.filter(m => m.award === row.name).map(m => m.label)
    if (JSON.stringify(labels) !== JSON.stringify(row.materials.filter(m => !m.endsWith('申请表')))) items.push('表单待同步')
  }
  return items
}
onMounted(async () => {
  try {
    const [data, services] = await Promise.all([aiPolicies(), props.admin ? listServices() : []])
    rows.value = data.versions || []
    templates.value = services.find(s => s.name === '奖助学金申请')?.materials || []
  } catch { failed.value = true }
})
</script>
<style scoped>
.registry { margin: 14px 0; font-size: 13px; line-height: 1.7; color: #516681; }
header { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; }
h2 { margin: 0; color: #162d50; font-size: 16px; }
details { padding: 10px 0; border-top: 1px solid #e4ecf6; }
summary { color: #223655; font-weight: 600; cursor: pointer; }
summary span { display: inline-block; margin-left: 14px; color: #536886; font-weight: 400; }
.issue { color: #ac5311; }
button { border: 0; background: transparent; cursor: pointer; color: #235dcc; }
</style>
