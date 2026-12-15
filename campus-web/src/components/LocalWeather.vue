<template>
  <el-popover trigger="click" placement="bottom-end" :width="258">
    <template #reference>
      <button type="button" class="weather" :title="[summary, details].filter(Boolean).join(' · ')" :aria-label="summary + '，设置天气位置'">
        <el-icon :size="18" :class="{ warm: icon === 'Sunny' }"><component :is="icon" /></el-icon>
        <template v-if="weather">
          <b>{{ weather.temp }}°C</b>
          <span class="area">{{ weather.city }}</span>
        </template>
        <span v-else>{{ busy ? '查询中' : '当地天气' }}</span>
      </button>
    </template>
    <section class="weather-panel">
      <strong>{{ summary }}</strong>
      <small v-if="details">{{ details }}</small>
      <small v-if="weather?.time">{{ new Date(weather.time).toLocaleString('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }) }} 更新</small>
      <small v-if="error" role="status" class="error">{{ error }}</small>
      <small>定位后会将保留两位小数的经纬度发给和风天气。也可直接输入城市。</small>
      <el-button type="primary" plain :loading="busy" @click="locate">
        <el-icon><Location /></el-icon>使用当前位置
      </el-button>
      <form @submit.prevent="search">
        <el-input v-model="city" maxlength="40" placeholder="城市或区县" aria-label="城市或区县" clearable />
        <el-button native-type="submit" :disabled="busy || !city.trim()">查询</el-button>
      </form>
      <a href="https://developer.qweather.com/attribution.html" target="_blank" rel="noopener noreferrer">数据来源 · 和风天气 ↗</a>
    </section>
  </el-popover>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import request from '@/utils/request'

const city = ref('')
const busy = ref(false)
const weather = ref(null)
const error = ref('')
const fallback = ref(false)
const summary = computed(() => {
  const w = weather.value
  return w ? w.city + (fallback.value ? '（默认）' : '') + ' · ' + w.text + ' ' + w.temp + '°C' : '当地天气'
})
const directions = {
  n: '北', nne: '东北偏北', ne: '东北', ene: '东北偏东', e: '东', ese: '东南偏东', se: '东南', sse: '东南偏南',
  s: '南', ssw: '西南偏南', sw: '西南', wsw: '西南偏西', w: '西', wnw: '西北偏西', nw: '西北', nnw: '西北偏北'
}
const details = computed(() => {
  const w = weather.value
  if (!w) return ''
  const dir = directions[w.compass?.toLowerCase()]
  return [
    w.feelsLike != null && '体感 ' + w.feelsLike + '°C',
    w.humidity != null && '湿度 ' + w.humidity + '%',
    w.scale >= 0 && (dir ? dir + '风 ' : '风力 ') + w.scale + ' 级'
  ].filter(Boolean).join(' · ')
})
const icon = computed(() => {
  const code = weather.value?.icon
  if (!code || (code >= 101 && code <= 103)) return 'PartlyCloudy'
  if (code === 100) return 'Sunny'
  if (code >= 150 && code <= 153) return 'MoonNight'
  if (code >= 302 && code <= 304) return 'Lightning'
  if ([300, 305, 309, 350].includes(code)) return 'Drizzling'
  if (code >= 300 && code < 400) return 'Pouring'
  return 'Cloudy'
})

let timer, expiry
let disposed = false
async function load(place, isDefault = false) {
  if (disposed) return
  busy.value = true
  error.value = ''
  try {
    weather.value = await request.post('/weather', place, { silent: true, timeout: 12000 })
    fallback.value = isDefault
    if (!disposed) {
      clearTimeout(timer)
      clearTimeout(expiry)
      expiry = setTimeout(() => { weather.value = null }, 1800000)
      timer = setTimeout(() => { if (!busy.value) load(place, isDefault) }, 900000)
    }
  } catch (e) {
    error.value = e.response?.status === 404 ? '未找到该城市，请检查名称。' : '天气查询失败，请稍后再试。'
  } finally {
    busy.value = false
  }
}

function search() {
  if (!busy.value && city.value.trim()) load({ city: city.value.trim() })
}

function locate() {
  if (busy.value || disposed) return
  if (!navigator.geolocation) {
    error.value = '当前浏览器不支持定位，请手动查询。'
    return
  }
  busy.value = true
  error.value = ''
  navigator.geolocation.getCurrentPosition(({ coords }) => {
    load({ lat: +coords.latitude.toFixed(2), lon: +coords.longitude.toFixed(2) })
  }, e => {
    busy.value = false
    if (!weather.value) load({ city: '广州' }, true)
    error.value = e.code === 1 ? '未获定位权限，可手动查询城市。' : '定位失败，请重试或手动查询。'
  }, { timeout: 8000, maximumAge: 300000 })
}

onMounted(async () => {
  try {
    const permission = await navigator.permissions?.query({ name: 'geolocation' })
    if (permission?.state === 'granted') return locate()
  } catch {
    // 部分浏览器只能在点击后请求定位。
  }
  if (!busy.value && !weather.value) load({ city: '广州' }, true)
})
onUnmounted(() => {
  disposed = true
  clearTimeout(expiry)
  clearTimeout(timer)
})
</script>

<style scoped>
.weather {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 34px;
  padding: 0 8px;
  border-radius: 999px;
  background: var(--accent-soft);
  border: 0;
  color: var(--ink-2);
  cursor: pointer;
  white-space: nowrap;
  font-size: 13px;
  font-weight: 500;
}
.weather .el-icon, .weather-panel a { color: var(--accent); }
.weather .warm { color: #cf7800; }
.area { max-width: 4em; overflow: hidden; text-overflow: ellipsis; font-size: 12px; color: var(--ink-3); }
.weather-panel { display: grid; gap: 10px; color: var(--ink-2); }
.weather-panel small, .weather-panel a { font-size: 12px; line-height: 1.6; }
.weather-panel small { color: var(--ink-3); }
.weather-panel .error { color: #b45309; }
.weather-panel form { display: flex; gap: 6px; }
@media (max-width: 480px) { .area { display: none; } }
</style>
