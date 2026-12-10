<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>角色与权限</h1>
        <p>四类角色的模块可见范围、权限点与数据边界；前端隐藏按钮，服务端仍会再次校验。</p>
      </div>
      <span class="chip plain">共 {{ roles.length }} 个角色 · {{ ACCESS_MODULES.length }} 个模块</span>
    </div>

    <section class="role-grid">
      <article
        v-for="item in roleCards"
        :key="item.role"
        class="role-tile"
        :style="{ '--role-accent': item.accent }"
      >
        <div class="tile-head">
          <span class="tile-dot"></span>
          <strong>{{ item.role }}</strong>
          <span class="tag gray">{{ item.scope }}</span>
        </div>
        <div class="tile-nums">
          <div><span>{{ item.modules.length }}</span><small>模块</small></div>
          <div><span>{{ item.permissions.length }}</span><small>权限点</small></div>
        </div>
        <div class="tile-modules">
          <span v-for="m in item.modules" :key="m" class="module-chip">{{ m }}</span>
        </div>
      </article>
    </section>

    <section class="card">
      <div class="card-title">
        <h2>模块 × 角色</h2>
        <span class="muted">「—」表示该角色不可见</span>
      </div>
      <div class="matrix-wrap">
        <table class="matrix">
          <thead>
            <tr>
              <th class="col-module">模块</th>
              <th v-for="r in roles" :key="r">{{ r }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in MODULE_MATRIX" :key="row.module">
              <td class="col-module">
                <strong>{{ row.module }}</strong>
                <small>{{ row.desc }}</small>
              </td>
              <td v-for="r in roles" :key="r">
                <span :class="cellClass(row[r])">{{ row[r] }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card">
      <div class="card-title">
        <h2>权限点 × 角色</h2>
        <span class="muted">与后端 Roles.java 保持一致</span>
      </div>
      <div class="matrix-wrap">
        <table class="matrix">
          <thead>
            <tr>
              <th class="col-perm">权限点</th>
              <th v-for="r in roles" :key="r">{{ r }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in PERMISSION_MATRIX" :key="row.key">
              <td class="col-perm">
                <strong>{{ row.label }}</strong>
                <small class="mono">{{ row.key }}</small>
                <small>{{ row.desc }}</small>
              </td>
              <td v-for="r in roles" :key="r">
                <span v-if="row[r]" class="mark yes">✓</span>
                <span v-else class="mark no">—</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="action-grid">
      <article v-for="item in roleCards" :key="item.role" class="action-card">
        <h3 :style="{ color: item.accent }">{{ item.role }}可执行动作</h3>
        <ul>
          <li v-for="a in item.actions" :key="a">{{ a }}</li>
        </ul>
      </article>
    </section>
  </div>
</template>

<script setup>
import { ROLE_ACCESS, ACCESS_MODULES, MODULE_MATRIX, PERMISSION_MATRIX } from '@/constants/access'

const roles = Object.keys(ROLE_ACCESS)
const roleCards = roles.map((role) => ({ role, ...ROLE_ACCESS[role] }))

function cellClass(value) {
  if (!value || value === '—') return 'cell muted-cell'
  if (value === '可用' || value === '可发起' || value === '全部' || value === '全局') return 'cell strong-cell'
  return 'cell'
}
</script>

<style scoped>
.role-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
  gap: 14px;
  margin-bottom: 18px;
}

.role-tile {
  position: relative;
  padding: 18px 20px;
  border-radius: 16px;
  border: 1px solid var(--line);
  background: linear-gradient(160deg, rgba(22, 35, 58, 0.9), rgba(12, 20, 35, 0.84));
  overflow: hidden;
}

.role-tile::before {
  content: '';
  position: absolute;
  inset: 0 0 auto 0;
  height: 2px;
  background: linear-gradient(90deg, var(--role-accent), transparent 70%);
}

.tile-head {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
}

.tile-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--role-accent);
  box-shadow: 0 0 10px var(--role-accent);
}

.tile-head strong {
  font-size: 15px;
}

.tile-nums {
  display: flex;
  gap: 26px;
  margin: 14px 0 12px;
}

.tile-nums div {
  display: flex;
  align-items: baseline;
  gap: 5px;
}

.tile-nums span {
  font-size: 26px;
  font-weight: 700;
  color: var(--role-accent);
  font-variant-numeric: tabular-nums;
}

.tile-nums small {
  font-size: 11.5px;
  color: var(--ink-4);
}

.tile-modules {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.module-chip {
  padding: 3px 9px;
  border-radius: 999px;
  font-size: 11.5px;
  color: var(--ink-2);
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--line);
}

.matrix-wrap {
  overflow-x: auto;
}

.matrix {
  width: 100%;
  border-collapse: collapse;
  min-width: 680px;
}

.matrix th,
.matrix td {
  padding: 12px 14px;
  text-align: center;
  border-bottom: 1px solid var(--line);
  font-size: 12.5px;
}

.matrix thead th {
  color: var(--ink-3);
  font-weight: 500;
  background: rgba(255, 255, 255, 0.03);
}

.matrix tbody tr:hover {
  background: rgba(56, 189, 248, 0.04);
}

.matrix tbody tr:last-child td {
  border-bottom: none;
}

.col-module,
.col-perm {
  text-align: left !important;
  min-width: 240px;
}

.col-module strong,
.col-perm strong {
  display: block;
  font-size: 13px;
  color: var(--ink-1);
}

.col-module small,
.col-perm small {
  display: block;
  margin-top: 3px;
  font-size: 11px;
  color: var(--ink-4);
}

.cell {
  color: var(--ink-2);
}

.strong-cell {
  color: #7dd3fc;
  font-weight: 600;
}

.muted-cell {
  color: var(--ink-4);
}

.mark {
  display: inline-grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 7px;
  font-size: 13px;
}

.mark.yes {
  color: #04121f;
  background: linear-gradient(135deg, #38bdf8, #22d3ee);
  font-weight: 700;
}

.mark.no {
  color: var(--ink-4);
  background: rgba(255, 255, 255, 0.04);
}

.action-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 14px;
  margin-top: 18px;
}

.action-card {
  padding: 18px 20px;
  border-radius: 15px;
  border: 1px solid var(--line);
  background: rgba(17, 27, 45, 0.66);
}

.action-card h3 {
  margin: 0 0 12px;
  font-size: 13.5px;
}

.action-card ul {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.action-card li {
  position: relative;
  padding-left: 14px;
  font-size: 12.5px;
  color: var(--ink-3);
  line-height: 1.55;
}

.action-card li::before {
  content: '';
  position: absolute;
  left: 0;
  top: 7px;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
  opacity: 0.6;
}
</style>
