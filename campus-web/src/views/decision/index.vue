<template>
  <div class="page decision">
    <div class="page-head">
      <h1>资格判定</h1>
      <span>校内规则预审 · 以学校当年通知为准</span>
    </div>

    <div class="columns">
      <section class="sheet intake">
        <header>
          <h2>我的情况</h2>
          <div class="form-actions">
            <button type="button" class="example" @click="example">填入示例</button>
            <button type="button" @click="clear">清空</button>
          </div>
        </header>
        <el-form label-position="top" @submit.prevent="run">
          <el-form-item label="要核对的项目">
            <el-select v-model="topic" aria-label="要核对的项目">
              <el-option v-for="name in topics" :key="name" :label="name" :value="name" />
            </el-select>
          </el-form-item>
          <div v-if="topic === topics[0]" class="policy-select">
            <button type="button" v-for="name in ['奖学金','国家助学金','转专业','毕业']" :key="name" @click="topic = name">{{ name }}</button>
          </div>
          <MaterialReview :key="reviewKey" :current="form" :allowed="visible.map(f => f.key)" :expanded="route.query.review === '1'"
            @confirm="applyReview" />
          <el-form-item class="description" label="情况描述">
            <template #label>情况描述<span class="optional">选填</span></template>
            <el-input v-model="question" type="textarea" :autosize="{ minRows: 2, maxRows: 5 }"
              maxlength="300" resize="none" aria-label="情况描述"
              placeholder="例如，我大二，成绩前 8%，综测前 12%。" />
          </el-form-item>
          <button v-if="topic === topics[0]" type="button" class="show-fields"
            @click="expanded = !expanded">{{ expanded ? '收起条件' : '展开填写具体条件' }} · 也可以只输入描述</button>
          <template v-if="topic !== topics[0] || expanded">
          <div class="condition-head">
            <h3>核对条件</h3>
            <span>不确定可留空，已填条件优先</span>
          </div>
          <div v-for="row in fieldRows" :key="row[0].key" class="fields">
            <el-form-item v-for="field in row" :key="field.key" :label="field.label"
              :error="errors[field.key]" :class="{ missing: missing.has(field.key) }">
              <el-select v-if="field.options" :ref="el => inputs[field.key] = el" clearable
                v-model="form[field.key]" placeholder="未填写" :aria-label="field.label">
                <el-option v-for="[value, label] in field.options" :key="String(value)" :value="value" :label="label" />
              </el-select>
              <el-input v-else :ref="el => inputs[field.key] = el" clearable
                v-model="form[field.key]" :inputmode="field.key === 'failed_courses' ? 'numeric' : 'decimal'"
                :aria-label="field.label" :placeholder="field.unit === '%' ? '如 10' : field.min + ' – ' + field.max">
                <template v-if="field.unit === '%'" #prefix>前</template>
                <template v-if="field.unit" #suffix><span class="unit">{{ field.unit }}</span></template>
              </el-input>
            </el-form-item>
          </div>
          </template>
          <el-button class="submit" native-type="submit" type="primary" size="large" :loading="loading">
            开始判定
          </el-button>
        </el-form>
      </section>

      <section ref="output" class="sheet result" aria-live="polite" :aria-busy="loading">
        <header><h2>判定结果</h2><span v-if="result">已核对 {{ items.length }} 项</span></header>
        <div v-if="!result" class="intro">
          <el-icon><DocumentChecked /></el-icon>
          <h3>{{ loading ? '正在逐条核对条件' : '从一项政策开始' }}</h3>
          <p>选择项目后，填写已知条件或直接描述情况。成绩排名和综测排名需要分别提供。</p>
          <p>结果会标出符合的条件、还差什么，以及办理材料和依据。</p>
        </div>
        <template v-else>
          <div v-if="user.isStudent && result.recommendations" class="pin">
            <b><TypewriterText :text="result.recommendations.next" /></b>
            <p>仅在本页签保留推荐摘要。刷新、退出或主动移除后清空。</p>
            <el-button size="small" plain type="primary" @click="pin">在工作台查看本次推荐</el-button>
          </div>
          <aside v-for="c in result.conflicts" :key="c.a + c.b">
            <b>同一学年请留意</b>
            <p><TypewriterText quiet :text="c.message" /></p><small>{{ c.source }}</small>
          </aside>
          <p v-if="!items.length">暂未匹配到规则，请检查项目或咨询学校。</p>
          <article v-for="item in items" :key="item.name">
            <header>
              <h3>{{ item.name }}</h3>
              <el-tag :type="item.type" round>{{ item.label }}</el-tag>
            </header>
            <strong v-if="item.amount && item.amount !== '—'">{{ item.amount }}</strong>
            <p v-for="line in item.unmet" :key="line" class="gap"><TypewriterText quiet :text="line" /></p>
            <div v-if="item.missing_fields.length" class="fill">
              请补充
              <button v-for="key in item.missing_fields" :key="key" @click="focusField(key)">
                {{ labels[key] || key }} ↗
              </button>
            </div>
            <details v-if="item.met.length" :open="items.length === 1">
              <summary>已符合 {{ item.met.length }} 条条件</summary>
              <p v-for="line in item.met" :key="line">✓ <TypewriterText quiet :text="line" /></p>
            </details>
            <div v-if="item.status === 'eligible'" class="ready">
              <b>办理材料</b>
              <p><TypewriterText quiet :text="item.materials.join('、')" /></p>
              <p><TypewriterText quiet :text="item.deadline" /></p>
              <el-button v-if="user.isStudent && topics.slice(2,5).includes(item.name)" type="primary" plain
                size="small" @click="apply(item)">填写申请</el-button>
            </div>
            <small>依据 · {{ item.source }}</small>
          </article>
        </template>
      </section>
    </div>
    <ApplyDialog v-model="applying" :service="service" :initial="prefill" @submitted="router.push(receipt($event))" />
  </div>
</template>

<script setup>
import { receipt } from '@/utils/applicationForm'
import TypewriterText from '@/components/TypewriterText.vue'
import { computed, nextTick, reactive, ref, watch } from 'vue'
import MaterialReview from '@/components/MaterialReview.vue'
import { useUserStore } from '@/store/user'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import ApplyDialog from '@/components/ApplyDialog.vue'
import { listServices, aiDecision } from '@/api'

const topics = ['按描述匹配', '奖学金', '国家奖学金', '国家励志奖学金', '国家助学金', '助学贷款', '资助', '转专业', '毕业', '全部项目']
const route = useRoute()
const user = useUserStore()
const router = useRouter()
const reviewKey = ref(0)
const service = ref(null)
const applying = ref(false)
const prefill = ref({})
const expanded = ref(false)
async function focusField(key) {
  expanded.value = true
  await nextTick()
  inputs[key]?.focus()
}
async function apply(item) {
  try {
    service.value = (await listServices()).find(s => s.name === '奖助学金申请')
    if (!service.value) return ElMessage.info('该项目暂未开放')
    prefill.value = { award: item.name }
    applying.value = true
  } catch { /* 已提示 */ }
}
function pin() {
  user.recommendations = result.value.recommendations
  router.push('/dashboard')
}
function applyReview(values) {
  expanded.value = true
  for (const field of visible.value) {
    if (values[field.key] != null) form[field.key] = field.options ? values[field.key] : String(values[field.key])
  }
  ElMessage.success('已填入所选字段，请核对后开始判定')
}
const topic = ref(topics.includes(route.query.topic) ? route.query.topic : topics[0])
const yesNo = [[true, '是'], [false, '否']]
const fields = [
  ['grade', '年级', '12', [[1, '大一'], [2, '大二'], [3, '大三'], [4, '大四']]],
  ['avg_score', '学年平均成绩', '2', null, 0, 100, '分'],
  ['gpa_rank_pct', '学习成绩排名', '1', null, 0.01, 100, '%'],
  ['comprehensive_rank_pct', '综合考评排名', '1', null, 0.01, 100, '%'],
  ['gpa', '平均学分绩点', '5', null, 0, 10],
  ['transfer_exam', '已通过转入学院考核', '5', yesNo],
  ['transfer_quota', '转入专业有名额', '5', yesNo],
  ['credits_ok', '已修满规定学分', '6', yesNo],
  ['defense_ok', '已通过毕业答辩', '6', yesNo],
  ['failed_courses', '未通过课程数', '1256', null, 0, 200, '门'],
  ['discipline', '违纪记录', '12356', [['无', '无'], ['有', '有']]],
  ['poverty_certified', '已通过困难认定', '234', yesNo]
].map(([key, label, ids, options, min, max, unit]) => ({ key, label, ids, options, min, max, unit }))
const labels = Object.fromEntries(fields.map(f => [f.key, f.label]))
const scope = { 奖学金: '12', 国家奖学金: '1', 国家励志奖学金: '2', 国家助学金: '3', 助学贷款: '4', 资助: '1234', 转专业: '5', 毕业: '6' }
const visible = computed(() => fields.filter(f => !scope[topic.value] ||
  [...scope[topic.value]].some(id => f.ids.includes(id))))
// 项目切换时保持两项排名并排，单独一项占满整行。
const fieldRows = computed(() => {
  const rows = []
  for (const field of visible.value) {
    const last = rows.at(-1)
    if (!last || last.length === 2 || field.key === 'gpa_rank_pct') rows.push([field])
    else last.push(field)
  }
  return rows
})
const groups = [['eligible', '初步符合', 'success'], ['need_info', '需补充', 'warning'], ['blocked', '未达条件', 'danger']]
const items = computed(() => groups.flatMap(([status, label, type]) =>
  (result.value?.details?.[status] || []).map(item => ({ ...item, status, label, type }))))
const missing = computed(() => new Set(items.value.flatMap(item => item.missing_fields)))
const loading = ref(false)
const result = ref(null)
const question = ref('')
const form = reactive({})
if (user.transfer?.profile) {
  if (topics.includes(user.transfer.topic)) topic.value = user.transfer.topic
  applyReview(user.transfer.profile)
  user.transfer = null
}
const inputs = {}
const output = ref()
const errors = ref({})
let revision = 0
watch([topic, question, form], () => {
  revision++
  errors.value = {}
  result.value = null
}, { flush: 'sync' })

function clear() {
  expanded.value = false
  reviewKey.value++
  question.value = ''
  fields.forEach(f => { form[f.key] = undefined })
  result.value = null
  errors.value = {}
}

function example() {
  clear()
  topic.value = '奖学金'
  Object.assign(form, { grade: 2, avg_score: '86', gpa_rank_pct: '8', comprehensive_rank_pct: '9',
    discipline: '无', failed_courses: '0', poverty_certified: true })
}

async function run() {
  if (loading.value) return
  const profile = {}
  const invalid = {}
  for (const f of visible.value) {
    const value = form[f.key]
    if (value == null || String(value).trim() === '') continue
    if (!f.options && (!/^\d+(\.\d+)?$/.test(String(value).trim()) || +value < f.min || +value > f.max ||
        (f.key === 'failed_courses' && !Number.isInteger(+value)))) {
      invalid[f.key] = '请填 ' + f.min + ' 至 ' + f.max + (f.key === 'failed_courses' ? ' 的整数' : '')
    }
    profile[f.key] = f.options ? value : Number(value)
  }
  errors.value = invalid
  const first = Object.keys(invalid)[0]
  if (first) return inputs[first]?.focus()
  const keyword = scope[topic.value] ? topic.value : ''
  const text = question.value.trim()
  if (!keyword && !text && !Object.keys(profile).length && topic.value === topics[0]) {
    return ElMessage.info('请选择项目，或填写你的情况')
  }
  const version = revision
  loading.value = true
  try {
    const res = await aiDecision({ profile, question: text || keyword || '全部项目',
      keyword: topic.value === '全部项目' ? '全部项目' : keyword })
    if (revision !== version) return
    result.value = res
    await nextTick()
    if (output.value?.getBoundingClientRect().top > window.innerHeight * 0.65) {
      output.value.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  } catch (err) {
    ElMessage.error(err.userMessage || '判定失败，请检查填写内容')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.policy-select, .show-fields { margin-top: 12px; }
.policy-select { display: flex; gap: 6px; margin-bottom: 14px; flex-wrap: wrap; justify-content: center; }
.policy-select button, .show-fields { border: 1px solid #d6e4ff; background: #f7faff; border-radius: 20px; color: #275ab8; padding: 5px 10px; font-size: 13px; cursor: pointer; }
.show-fields { display: block; width: 100%; border: 0; padding: 10px; border-radius: 8px; }

.pin { background: #f2f7ff; color: #284c8c; border-radius: 10px; padding: 14px; line-height: 1.6; font-size: 13px; }
.decision { padding-bottom: 24px; }
.columns { display: grid; grid-template-columns: minmax(360px, .95fr) minmax(0, 1.05fr); gap: 18px; align-items: start; }
.sheet { background: var(--surface, white); border: 1px solid var(--line); border-radius: 18px; box-shadow: var(--shadow-1); padding: 22px; min-width: 0; }
header { display: flex; justify-content: space-between; gap: 8px; align-items: center; }
.sheet > header { margin-bottom: 20px; }
h2, h3 { margin: 0; font-size: 17px; }
h3 { font-size: 16px; }
.page-head span, header span, small, .intro p { color: #61728e; font-size: 13px; }
.intake { container-type: inline-size; }
.intake > header { margin-bottom: 14px; }
.form-actions { display: flex; align-items: center; gap: 12px; }
.form-actions button {
  padding: 6px 0;
  border: 0;
  background: transparent;
  color: var(--ink-3);
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}
.form-actions .example { color: var(--accent); font-weight: 500; }
.form-actions button + button { display: flex; align-items: center; gap: 12px; }
.form-actions button + button::before { content: ""; height: 12px; border-left: 1px solid #d8e0ed; }
.form-actions button:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; border-radius: 3px; }
.intake :deep(.el-form-item) { margin-bottom: 0; min-width: 0; }
.intake :deep(.el-form-item .el-form-item__label) {
  display: flex;
  width: 100%;
  align-items: baseline;
  justify-content: center;
  padding: 0;
  text-align: center;
  margin-bottom: 6px;
  font-size: 13px;
  font-weight: 500;
  line-height: 20px;
  color: var(--ink-2);
}
.intake :deep(.el-input__wrapper),
.intake :deep(.el-select__wrapper) { min-height: 36px; padding: 0 11px; }
/* 等宽留白让选中值保持在控件中央，清空图标出现时也不会移动。 */
.intake :deep(.el-select__wrapper) { position: relative; padding-inline: 34px; }
.intake :deep(.el-select__suffix) { position: absolute; right: 11px; }
.intake :deep(.el-select__selected-item),
.intake :deep(.el-textarea__inner),
.intake :deep(.el-input__inner) { text-align: center; }
.intake :deep(.el-textarea__inner) { padding: 8px 11px; line-height: 1.6; }
.intake :deep(.el-form-item__error) { position: static; line-height: 1.4; width: 100%; text-align: center; }
.intake :deep(.is-error .el-input__wrapper) { box-shadow: 0 0 0 1px var(--el-color-danger) inset !important; }
.intake :deep(.el-input__inner) { font-variant-numeric: tabular-nums; }
.fields :deep(.el-input__wrapper) { position: relative; padding-inline: 36px; }
.fields :deep(.el-input__prefix) { position: absolute; left: 11px; }
.fields :deep(.el-input__suffix) { position: absolute; right: 11px; }
.fields :deep(.el-input__suffix-inner) { gap: 3px; }
.fields :deep(.el-input__suffix-inner > :first-child) { margin-left: 0; }
.intake .description { margin-top: 14px; }
.optional, .condition-head span { color: var(--ink-3); font-size: 12px; font-weight: 400; }
.optional { margin-left: 7px; }
.condition-head {
  margin: 18px 0 12px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: center;
  text-align: center;
  gap: 4px 12px;
}
.condition-head h3 { font-size: 14px; }
.fields { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); gap: 12px 16px; }
.fields + .fields { margin-top: 13px; }
.submit { width: 100%; margin-top: 20px; }
@container (max-width: 279px) {
  .fields { grid-auto-flow: row; }
  .form-actions, .form-actions button + button { gap: 8px; }
}
.intake .el-form-item.missing :deep(.el-form-item__label) { color: #a65c08; }
.result { scroll-margin-top: 82px; overflow-wrap: anywhere; font-size: 14px; line-height: 1.7; }
.intro { max-width: 320px; padding: 44px 8px; margin: auto; text-align: center; }
.intro .el-icon { font-size: 26px; color: #2863de; background: #edf4ff; border-radius: 16px; padding: 16px; box-sizing: content-box; margin-bottom: 12px; }
p { margin: 6px 0; }
article { border-top: 1px solid var(--line); padding: 18px 0; }
article:last-child { padding-bottom: 0; }
article strong { display: block; color: #2058be; margin: 5px 0; }
aside, .ready { border-radius: 12px; padding: 12px 14px; background: #fff6e4; color: #8c5206; margin-bottom: 16px; }
.ready { background: #f3f8ff; color: #304f78; margin: 12px 0; }
.gap { color: #b7383a; }
summary, .fill button { cursor: pointer; color: #215cc4; }
.fill, details { margin: 10px 0; }
.fill button { background: #edf4ff; border: 0; font: inherit; margin: 3px; padding: 3px 8px; border-radius: 8px; }
@media (max-width: 1080px) { .columns { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 560px) { .sheet { padding: 16px; } .fields { column-gap: 10px; } .page-head { flex-wrap: wrap; } }
</style>
