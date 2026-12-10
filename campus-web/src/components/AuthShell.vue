<template>
  <main class="auth-page">
    <aside class="auth-aside">
      <div class="auth-brand">
        <img class="brand-mark" src="/logo.png" alt="校园办事通" />
        <span class="brand-text">
          <strong>校园办事通</strong>
          <small>ONE · CLICK · CAMPUS</small>
        </span>
      </div>

      <div class="auth-context">
        <p class="eyebrow">// CAMPUS AGENT 2.0</p>
        <h2>一句话，<br />办完一件事</h2>
        <p class="tagline">智能识别 · 表单预填 · 全程可追踪</p>

        <div class="flow">
          <div class="flow-item">
            <span class="idx">01</span>
            <div>
              <strong>说出你要办的事</strong>
              <p>“我要开在读证明”</p>
            </div>
          </div>
          <div class="flow-line"></div>
          <div class="flow-item">
            <span class="idx">02</span>
            <div>
              <strong>智能匹配事项</strong>
              <p>自动带出表单与材料清单</p>
            </div>
          </div>
          <div class="flow-line"></div>
          <div class="flow-item">
            <span class="idx">03</span>
            <div>
              <strong>审批与办理</strong>
              <p>辅导员审批，办事员办结</p>
            </div>
          </div>
        </div>
      </div>

      <ul class="auth-points">
        <li><span class="dot"></span>9 类高频校园事项</li>
        <li><span class="dot"></span>四类角色独立工作台</li>
        <li><span class="dot"></span>材料照片不出内网</li>
      </ul>
    </aside>

    <section class="auth-main">
      <div class="auth-card">
        <header class="auth-heading">
          <p class="eyebrow">ACCOUNT ACCESS</p>
          <h1>{{ title }}</h1>
          <p v-if="subtitle" class="sub">{{ subtitle }}</p>
        </header>

        <slot />

        <footer v-if="$slots.footer" class="auth-footer">
          <slot name="footer" />
        </footer>
      </div>
    </section>
  </main>
</template>

<script setup>
defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: '' }
})
</script>

<style scoped>
.auth-page {
  min-height: 100dvh;
  display: grid;
  grid-template-columns: minmax(360px, 46%) minmax(0, 1fr);
  background:
    radial-gradient(900px 600px at 8% -10%, rgba(37, 99, 235, 0.08), transparent 62%),
    radial-gradient(760px 520px at 95% 10%, rgba(15, 118, 110, 0.05), transparent 62%),
    linear-gradient(180deg, #f5f7fa, #f7f9fc);
}

.auth-aside {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: clamp(24px, 6vh, 56px);
  padding: clamp(28px, 4vw, 56px);
  border-right: 1px solid var(--line);
  overflow: hidden;
}

.auth-aside::before {
  content: '';
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(15, 23, 42, 0.035) 1px, transparent 1px),
    linear-gradient(90deg, rgba(15, 23, 42, 0.035) 1px, transparent 1px);
  background-size: 46px 46px;
  mask-image: radial-gradient(120% 90% at 20% 0%, #000 0%, transparent 74%);
  pointer-events: none;
}

.auth-aside::after {
  content: '';
  position: absolute;
  top: -22%;
  right: -20%;
  width: 540px;
  height: 540px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(37, 99, 235, 0.08), transparent 64%);
  pointer-events: none;
}

.auth-aside > * {
  position: relative;
  z-index: 1;
}

.auth-brand {
  display: flex;
  align-items: center;
  gap: 11px;
}

.brand-mark {
  width: 42px;
  height: 42px;
  border-radius: 12px;
  display: block;
  padding: 5px;
  background: #ffffff;
  border: 1px solid var(--line);
  object-fit: contain;
  box-shadow: 0 6px 16px rgba(15, 23, 42, 0.07);
}

.brand-text {
  display: flex;
  flex-direction: column;
  line-height: 1.25;
}

.brand-text strong {
  color: var(--ink-1);
  font-size: 17px;
  font-weight: 700;
  letter-spacing: 0.02em;
}

.brand-text small {
  color: var(--ink-4);
  font-size: 9px;
  letter-spacing: 0.16em;
}

.auth-context {
  width: min(100%, 480px);
}

.eyebrow {
  margin: 0 0 12px;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.16em;
  color: var(--accent);
  font-family: 'JetBrains Mono', Consolas, monospace;
}

.auth-context h2 {
  margin: 0;
  font-size: clamp(32px, 3.4vw, 48px);
  line-height: 1.22;
  letter-spacing: -0.03em;
  font-weight: 700;
  color: var(--ink-1);
}

.tagline {
  margin: 14px 0 0;
  font-size: 14px;
  color: var(--ink-3);
  letter-spacing: 0.04em;
}

.flow {
  margin-top: 30px;
  display: flex;
  flex-direction: column;
}

.flow-item {
  display: flex;
  align-items: center;
  gap: 14px;
}

.flow-item .idx {
  width: 34px;
  height: 34px;
  flex-shrink: 0;
  border-radius: 10px;
  display: grid;
  place-items: center;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 12px;
  color: var(--accent);
  background: #eef4ff;
  border: 1px solid #dbe7fc;
}

.flow-item strong {
  display: block;
  font-size: 13.5px;
  color: var(--ink-1);
}

.flow-item p {
  margin: 3px 0 0;
  font-size: 12px;
  color: var(--ink-4);
}

.flow-line {
  width: 1px;
  height: 18px;
  margin-left: 17px;
  background: linear-gradient(180deg, rgba(37, 99, 235, 0.35), transparent);
}

.auth-points {
  list-style: none;
  margin: auto 0 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 10px 22px;
}

.auth-points li {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 12px;
  color: var(--ink-4);
}

.auth-points .dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--accent);
}

.auth-main {
  display: grid;
  place-items: center;
  padding: 40px clamp(24px, 6vw, 96px);
}

.auth-card {
  width: min(100%, 408px);
  padding: 30px 32px;
  border-radius: 18px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.78);
  backdrop-filter: blur(22px);
  box-shadow: var(--shadow-2);
}

.auth-heading {
  margin-bottom: 22px;
}

.auth-heading .eyebrow {
  margin-bottom: 9px;
  color: var(--ink-4);
}

.auth-heading h1 {
  margin: 0;
  font-size: 27px;
  line-height: 1.3;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--ink-1);
}

.sub {
  margin: 9px 0 0;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--ink-3);
}

.auth-footer {
  margin-top: 22px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  font-size: 12.5px;
  color: var(--ink-3);
}

.link {
  color: var(--accent);
  cursor: pointer;
  font-weight: 500;
}

.link:hover {
  opacity: 0.8;
  text-decoration: none;
}

:deep(.el-input__wrapper) {
  min-height: 44px;
}

:deep(.submit-btn) {
  width: 100%;
  min-height: 46px;
  margin-top: 4px;
  font-weight: 600;
  letter-spacing: 0.03em;
}

@media (max-width: 900px) {
  .auth-page {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto 1fr;
  }

  .auth-aside {
    gap: 10px;
    padding: 22px max(20px, calc((100vw - 420px) / 2));
    border-right: none;
    border-bottom: 1px solid var(--line);
  }

  .auth-aside::after {
    display: none;
  }

  .auth-context h2 {
    font-size: 24px;
    line-height: 1.3;
  }

  .tagline {
    margin-top: 6px;
    font-size: 13px;
  }

  .flow,
  .auth-points {
    display: none;
  }

  .auth-main {
    place-items: start center;
    padding: 26px 20px 34px;
  }

  .auth-card {
    padding: 24px 22px;
  }

  .auth-heading h1 {
    font-size: 23px;
  }
}
</style>
