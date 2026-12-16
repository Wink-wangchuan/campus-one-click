<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>智能办事</h1>
        <p>直接说出你要办的事，系统会匹配事项、带出表单与材料清单。</p>
      </div>
    </div>

    <div class="assistant-grid">
      <section class="console">
        <div class="console-head">
          <span class="console-dot"></span>
          <span>办事意图识别</span>
          <span class="console-tag">事项匹配 · 政策问答</span>
        </div>

        <div class="console-body">
          <div v-if="!history.length" class="welcome">
            <div class="welcome-icon"><el-icon><Compass /></el-icon></div>
            <h2>一句话，找到该办的事</h2>
            <p>说明用途和份数，可直接带入申请表。咨询条件可接着追问。</p>
            <div class="scenes">
              <button v-for="[title, q] in scenes" :key="title" @click="useTip(q)">{{ title }}</button>
            </div>
          </div>

          <div v-for="(turn, idx) in history" :key="idx" class="turn">
            <div class="bubble user">{{ turn.query }}</div>
            <LabWiseEntry v-if="turn.lab" :direct="turn.lab === 'open'" />
            <div v-else-if="turn.results.length" class="bubble bot">
              <p class="bot-lead"><TypewriterText :text="'为你匹配到 ' + turn.results.length + ' 个事项'" /></p>
              <div class="match-list">
                <div
                  v-for="m in turn.results"
                  :key="m.service.code"
                  class="match-item"
                >
                  <div class="match-main">
                    <span class="tag cyan">{{ m.service.category }}</span>
                    <strong>{{ m.service.name }}</strong>
                    <span class="match-sum">{{ m.service.summary }}</span>
                  </div>
                  <div class="match-side">

                    <el-button size="small" type="primary" @click="openApply(m.service, turn.query)">
                      去办理
                    </el-button>
                  </div>
                </div>
              </div>
            </div>
            <div v-else class="bubble bot">
              <p><TypewriterText text="没有找到直接匹配的事项，可以换个说法继续咨询。" /></p>
              <el-button text type="primary" @click="askCampus(userStore, router, turn.query)">继续向校园助手咨询</el-button> 或到
              <span class="link" @click="router.push('/services')">办事大厅</span> 浏览全部事项。
            </div>
            <el-button v-if="!turn.lab && turn.results.length" text type="primary"
              @click="askCampus(userStore, router, turn.query)">带着这个问题继续咨询 →</el-button>
          </div>
        </div>

        <div class="composer">
          <el-input
            v-model="query"
            type="textarea"
            :rows="2"
            resize="none"
            maxlength="200"
            placeholder="例如：我要开一份在读证明，用于实习"
            @keydown.enter.exact="onEnter"
          />
          <el-button type="primary" :loading="loading" @click="submit">
            <el-icon><Promotion /></el-icon> 识别
          </el-button>
        </div>
      </section>

      <aside class="tips">
        <section class="card">
          <div class="card-title"><h2>可以这样说</h2></div>
          <div class="tip-list">
            <button
              v-for="tip in tips"
              :key="tip"
              class="tip-item"
              @click="useTip(tip)"
            >
              {{ tip }}
            </button>
          </div>
        </section>

        <section class="card">
          <div class="card-title"><h2>办理流程</h2></div>
          <div class="mini-flow">
            <div v-for="(step, i) in ['匹配事项', '填写表单', '上传材料', '辅导员审批', '办事员办结']" :key="step" class="mini-step">
              <span>{{ String(i + 1).padStart(2, '0') }}</span>
              <p>{{ step }}</p>
            </div>
          </div>
        </section>
      </aside>
    </div>

    <ApplyDialog v-model="applyVisible" :service="current" :initial="initial" @submitted="onSubmitted" />
  </div>
</template>

<script setup>
import { receipt } from '@/utils/applicationForm'
import TypewriterText from '@/components/TypewriterText.vue'
import { askCampus, formHints, isQuestion } from '@/utils/intent'
import { computed, nextTick, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { matchServices } from '@/api'
import { routeLabRequest } from '@/utils/labwise'
import LabWiseEntry from '@/components/LabWiseEntry.vue'
import { useUserStore } from '@/store/user'
import ApplyDialog from '@/components/ApplyDialog.vue'

const router = useRouter()
const userStore = useUserStore()
const isStudent = computed(() => userStore.isStudent)

const query = ref('')
const loading = ref(false)
const history = ref([])
const applyVisible = ref(false)
const current = ref(null)

const initial = ref({})
const scenes = [['实习证明', '我要开一份在读证明用于实习'], ['奖助资格', '我大二，能申请国家奖学金吗？'],
  ['实验室预约', '我想预约机房'], ['宿舍调换', '我想换宿舍']]
const tips = [
  '我要开在读证明，用于实习',
  '我想申请国家助学金',
  '下周要借多媒体教室办活动',
  '我想预约机房',
  '我想换宿舍',
  '校园卡丢了怎么补办'
]

function useTip(tip) {
  query.value = tip
  submit()
}

function onEnter(event) {
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  submit()
}

async function submit() {
  const q = query.value.trim()
  if (!q || loading.value) return
  loading.value = true
  try {
    const lab = routeLabRequest(q, history.value.at(-1)?.lab)
    if (!lab && isQuestion(q)) return askCampus(userStore, router, q)
    const publicTopic = ['在读证明','成绩单','请假','销假','国家奖学金','奖学金','助学金','场地预约','宿舍调换','校园卡','档案'].find(t => q.includes(t))
    const results = lab ? [] : (await matchServices(publicTopic || q)) || []
    history.value.push({ query: q, results, lab })
    query.value = ''
    await nextTick()
    document.querySelector('.console-body')?.scrollTo({ top: 999999, behavior: 'smooth' })
  } catch {
    history.value.push({ query: q, results: [] })
  } finally {
    loading.value = false
  }
}

function openApply(service, text) {
  initial.value = formHints(service, text)
  if (!isStudent.value) {
    ElMessage.info('当前身份可查看流程，办理请使用学生账号')
    return
  }
  current.value = service
  applyVisible.value = true
}

function onSubmitted(result) {
  router.push(receipt(result))
}
</script>

<style scoped>
.scenes { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; margin: 20px auto; width: min(100%, 360px); }
.scenes button { border: 1px solid #d5e3fa; border-radius: 12px; background: #f3f8ff; color: #2053ae; padding: 13px 8px; font-weight: 600; cursor: pointer; }
.scenes button:hover { border-color: #648eec; }

.assistant-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(260px, 320px);
  gap: 16px;
}

.console {
  display: flex;
  flex-direction: column;
  min-height: min(560px, 68dvh);
  border-radius: 18px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.78);
  box-shadow: var(--shadow-1);
  overflow: hidden;
}

.console-head {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 14px 18px;
  border-bottom: 1px solid var(--line);
  font-size: 12.5px;
  color: var(--ink-3);
}

.console-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--accent);
}

.console-tag {
  margin-left: auto;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 12px;
  color: var(--success);
}

.console-body {
  flex: 1;
  padding: 20px;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.welcome {
  margin: auto;
  text-align: center;
  max-width: 420px;
}

.welcome-icon {
  width: 62px;
  height: 62px;
  margin: 0 auto 16px;
  border-radius: 18px;
  display: grid;
  place-items: center;
  font-size: 28px;
  color: var(--accent);
  background: #eef4ff;
  border: 1px solid #dbe7fc;
}

.welcome h2 {
  margin: 0;
  font-size: 18px;
}

.welcome p {
  margin: 10px 0 0;
  font-size: 12.5px;
  color: var(--ink-4);
  line-height: 1.7;
}

.turn {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.bubble {
  max-width: 92%;
  padding: 12px 15px;
  border-radius: 14px;
  font-size: 13px;
  line-height: 1.65;
}

.bubble.user {
  align-self: flex-end;
  color: #ffffff;
  background: var(--accent);
  border: 1px solid var(--accent);
}

.bubble.bot {
  align-self: flex-start;
  width: 100%;
  color: var(--ink-2);
  background: #f8fafc;
  border: 1px solid var(--line);
}

.bot-lead {
  margin: 0 0 10px;
  color: var(--ink-3);
  font-size: 12.5px;
}

.match-list {
  display: flex;
  flex-direction: column;
  gap: 9px;
}

.match-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 12px 14px;
  border-radius: 11px;
  background: #ffffff;
  border: 1px solid var(--line);
}

.match-main {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.match-main strong {
  font-size: 13.5px;
  color: var(--ink-1);
}

.match-sum {
  font-size: 11.5px;
  color: var(--ink-4);
}

.match-side {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.score {
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 12px;
  color: var(--accent);
}

.composer {
  display: flex;
  gap: 10px;
  padding: 14px 16px;
  border-top: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.72);
}

.composer .el-textarea {
  flex: 1;
}

.tips {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.tip-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.tip-item {
  text-align: left;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid var(--line);
  background: #ffffff;
  color: var(--ink-2);
  font-size: 12.5px;
  cursor: pointer;
  transition: all 0.16s ease;
}

.tip-item:hover {
  border-color: rgba(37, 99, 235, 0.28);
  color: var(--accent);
  background: #f7f9ff;
}

.mini-flow {
  display: flex;
  flex-direction: column;
  gap: 9px;
}

.mini-step {
  display: flex;
  align-items: center;
  gap: 10px;
}

.mini-step span {
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 10.5px;
  color: var(--accent);
  width: 24px;
  height: 24px;
  border-radius: 7px;
  display: grid;
  place-items: center;
  background: #eef4ff;
  border: 1px solid #dbe7fc;
  flex-shrink: 0;
}

.mini-step p {
  margin: 0;
  font-size: 12.5px;
  color: var(--ink-3);
}

@media (max-width: 980px) {
  .assistant-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .tips {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  }
}
</style>
