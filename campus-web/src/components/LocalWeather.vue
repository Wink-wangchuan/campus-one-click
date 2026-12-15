<template>
  <span v-if="weather" class="weather" role="img" :title="tooltip" :aria-label="tooltip">
    <el-icon :size="18" :class="{ warm: icon === 'Sunny' }"><component :is="icon" /></el-icon>
    <b>{{ weather.temp }}°C</b>
    <span class="area">{{ weather.city }}</span>
  </span>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import request from '@/utils/request'

const weather = ref(null)
const fallback = ref(false)
const directions = {
  n: '北', nne: '东北偏北', ne: '东北', ene: '东北偏东', e: '东', ese: '东南偏东', se: '东南', sse: '东南偏南',
  s: '南', ssw: '西南偏南', sw: '西南', wsw: '西南偏西', w: '西', wnw: '西北偏西', nw: '西北', nnw: '西北偏北'
}
const tooltip = computed(() => {
  const w = weather.value
  if (!w) return ''
  const dir = directions[w.compass?.toLowerCase()]
  return [
    w.city + (fallback.value ? '（默认）' : '') + ' · ' + w.text + ' ' + w.temp + '°C',
    w.feelsLike != null && '体感 ' + w.feelsLike + '°C',
    w.humidity != null && '湿度 ' + w.humidity + '%',
    w.scale >= 0 && (dir ? dir + '风 ' : '风力 ') + w.scale + ' 级',
    '和风天气'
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

let timer
let disposed = false

async function currentPlace() {
  try {
    const permission = await navigator.permissions?.query({ name: 'geolocation' })
    if (permission?.state === 'granted' && navigator.geolocation && !disposed) {
      const { coords } = await new Promise((resolve, reject) => {
        navigator.geolocation.getCurrentPosition(resolve, reject, { timeout: 8000, maximumAge: 300000 })
      })
      return { lat: +coords.latitude.toFixed(2), lon: +coords.longitude.toFixed(2) }
    }
  } catch {
    // 无定位授权或定位超时时使用默认城市。
  }
  return { city: '广州' }
}

async function refresh() {
  const place = await currentPlace()
  if (disposed) return
  try {
    weather.value = await request.post('/weather', place, { silent: true, timeout: 12000 })
    fallback.value = Boolean(place.city)
  } catch {
    weather.value = null
  } finally {
    if (!disposed) timer = setTimeout(refresh, 15 * 60 * 1000)
  }
}

onMounted(refresh)
onUnmounted(() => {
  disposed = true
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
  cursor: default;
  white-space: nowrap;
  font-size: 13px;
  font-weight: 500;
}
.weather .el-icon { color: var(--accent); }
.weather .warm { color: #cf7800; }
.area { max-width: 4em; overflow: hidden; text-overflow: ellipsis; font-size: 12px; color: var(--ink-3); }
@media (max-width: 480px) { .area { display: none; } }
</style>
