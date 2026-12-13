<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>资格判定</h2>
        <p>把成绩与家庭情况填进来，逐条比对政策规则：能申请什么、不符合什么、还缺什么材料。</p>
      </div>
      <span class="chip plain">规则比对，不走大模型 · 结论可复现</span>
    </div>

    <div class="grid">
      <section class="card">
        <h3>我的情况</h3>
        <el-form :model="form" label-position="top" class="form">
          <div class="two">
            <el-form-item label="年级">
              <el-select v-model="form.grade" placeholder="请选择" style="width: 100%">
                <el-option :value="1" label="大一" />
                <el-option :value="2" label="大二" />
                <el-option :value="3" label="大三" />
                <el-option :value="4" label="大四" />
              </el-select>
            </el-form-item>
            <el-form-item label="学年平均成绩">
              <el-input-number v-model="form.avg_score" :min="0" :max="100" :step="1" style="width: 100%" />
            </el-form-item>
          </div>
          <div class="two">
            <el-form-item label="平均学分绩点">
              <el-input-number v-model="form.gpa" :min="0" :max="5" :step="0.1" :precision="2" style="width: 100%" />
            </el-form-item>
            <el-form-item label="成绩排名（百分位）">
              <el-input-number v-model="form.gpa_rank_pct" :min="0" :max="100" :step="1" style="width: 100%" />
            </el-form-item>
          </div>
          <div class="two">
            <el-form-item label="违纪记录">
              <el-select v-model="form.discipline" style="width: 100%">
                <el-option value="无" label="无" />
                <el-option value="有" label="有" />
              </el-select>
            </el-form-item>
            <el-form-item label="不及格课程门数">
              <el-input-number v-model="form.failed_courses" :min="0" :max="30" :step="1" style="width: 100%" />
            </el-form-item>
          </div>
          <div class="two">
            <el-form-item label="已通过困难认定">
              <el-switch v-model="form.poverty_certified" />
            </el-form-item>
            <el-form-item label="转入专业有名额">
              <el-switch v-model="form.transfer_quota" />
            </el-form-item>
          </div>
          <el-form-item label="也可以直接描述（选填）">
            <el-input
              v-model="question"
              type="textarea"
              :rows="2"
              maxlength="300"
              show-word-limit
              placeholder="例如：我大二，排名前 18%，平均 82 分，困难认定过了，能申请哪些资助？"
            />
          </el-form-item>
          <el-button type="primary" class="submit" :loading="loading" @click="run">
            开始判定
          </el-button>
        </el-form>
      </section>

      <section class="card result">
        <h3>判定结果</h3>
        <div v-if="!result" class="empty">
          左侧填好情况后点「开始判定」，结果会按「可申请 / 不符合 / 需补充」分组，并附政策出处。
        </div>
        <template v-else>
          <div class="block ok">
            <div class="block-head">可申请 <span>{{ result.eligible?.length || 0 }}</span></div>
            <ul>
              <li v-for="(n, i) in result.eligible" :key="'e' + i">{{ n }}</li>
              <li v-if="!result.eligible?.length" class="none">暂无符合条件的项目</li>
            </ul>
          </div>
          <div class="block no">
            <div class="block-head">不符合 <span>{{ result.blocked?.length || 0 }}</span></div>
            <ul>
              <li v-for="(n, i) in result.blocked" :key="'b' + i">{{ n }}</li>
              <li v-if="!result.blocked?.length" class="none">无</li>
            </ul>
          </div>
          <div class="block need">
            <div class="block-head">需补充 <span>{{ result.need_info?.length || 0 }}</span></div>
            <ul>
              <li v-for="(n, i) in result.need_info" :key="'n' + i">{{ n }}</li>
              <li v-if="!result.need_info?.length" class="none">无</li>
            </ul>
          </div>
          <div v-if="result.conflicts && result.conflicts.length" class="block warn">
            <div class="block-head">冲突提示</div>
            <ul>
              <li v-for="(c, i) in result.conflicts" :key="'c' + i">
                {{ typeof c === 'string' ? c : c.message || JSON.stringify(c) }}
              </li>
            </ul>
          </div>
          <div v-if="result.answer" class="answer">{{ result.answer }}</div>
          <div v-if="result.sources && result.sources.length" class="sources">
            依据：<span v-for="(s, i) in result.sources" :key="'s' + i">{{ s }}<em v-if="i < result.sources.length - 1">、</em></span>
          </div>
          <p class="trace">判定编号 {{ result.decision_id }} · 画像已掩码留痕，问题原文不落库</p>
        </template>
      </section>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { aiDecision } from '@/api'

const loading = ref(false)
const result = ref(null)
const question = ref('')

const form = reactive({
  grade: 2,
  avg_score: 82,
  gpa: 2.8,
  gpa_rank_pct: 18,
  discipline: '无',
  failed_courses: 0,
  poverty_certified: true,
  transfer_quota: true
})

async function run() {
  loading.value = true
  try {
    const profile = {}
    Object.keys(form).forEach((k) => {
      const v = form[k]
      if (v !== null && v !== undefined && v !== '') profile[k] = v
    })
    const res = await aiDecision({ profile, question: question.value.trim() })
    result.value = res
  } catch (err) {
    ElMessage.error(err.userMessage || '判定失败，请检查填写内容')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.page { padding: 4px 2px 24px; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 18px; }
.page-head h2 { margin: 0 0 6px; font-size: 22px; }
.page-head p { margin: 0; color: #64748b; font-size: 14px; }
.chip { padding: 6px 12px; border-radius: 999px; background: #eff6ff; color: #1d4ed8; font-size: 13px; white-space: nowrap; }
.grid { display: grid; grid-template-columns: minmax(0, 420px) minmax(0, 1fr); gap: 18px; align-items: start; }
.card { background: #fff; border: 1px solid #e8eef7; border-radius: 16px; padding: 20px 22px; box-shadow: 0 10px 30px rgba(15, 23, 42, .04); }
.card h3 { margin: 0 0 14px; font-size: 16px; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.form :deep(.el-form-item) { margin-bottom: 12px; }
.submit { width: 100%; height: 42px; }
.empty { color: #94a3b8; font-size: 13.5px; line-height: 1.8; padding: 26px 4px; }
.block { border-radius: 12px; padding: 12px 14px; margin-bottom: 10px; border: 1px solid #eef2f9; background: #fafcff; }
.block-head { font-size: 13.5px; font-weight: 600; color: #334155; margin-bottom: 6px; }
.block-head span { display: inline-block; min-width: 20px; padding: 1px 7px; margin-left: 4px; border-radius: 999px; background: #eef2f7; color: #475569; font-weight: 500; font-size: 12px; }
.block ul { margin: 0; padding-left: 18px; color: #475569; font-size: 13px; line-height: 1.9; }
.block li.none { list-style: none; margin-left: -18px; color: #9aa7b8; }
.block.ok { background: #f2fbf5; border-color: #d7f0e0; }
.block.no { background: #fdf5f5; border-color: #f6dede; }
.block.need { background: #fffbf1; border-color: #f7e9c8; }
.block.warn { background: #fff7ed; border-color: #fed7aa; }
.answer { margin-top: 8px; padding: 12px 14px; border-radius: 12px; background: #f6f9ff; color: #334155; font-size: 13px; line-height: 1.9; white-space: pre-wrap; }
.sources { margin-top: 10px; font-size: 12.5px; color: #64748b; }
.sources em { font-style: normal; }
.trace { margin: 10px 0 0; font-size: 12px; color: #9aa7b8; }
@media (max-width: 1100px) { .grid { grid-template-columns: 1fr; } }
</style>
