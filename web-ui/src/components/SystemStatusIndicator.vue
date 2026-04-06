<template>
  <div class="flex items-center space-x-2">
    <!-- System Status -->
    <div class="flex items-center space-x-1">
      <div
        :class="[
          'w-2 h-2 rounded-full',
          systemStatus === 'healthy' ? 'bg-success-500 animate-pulse-green' : 'bg-error-500'
        ]"
      ></div>
      <span class="text-sm font-medium" :class="systemStatus === 'healthy' ? 'text-success-500' : 'text-error-500'">
        {{ systemStatus === 'healthy' ? 'System Healthy' : 'System Issues' }}
      </span>
    </div>

    <!-- Connection Status -->
    <div class="text-sm text-surface-600-300-token">
      {{ connectionStatus }}
    </div>

    <!-- Last Updated -->
    <div class="text-xs text-surface-500">
      Updated {{ lastUpdated }}
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { machineUseAPI } from '../utils/api'
import { formatDistanceToNow } from 'date-fns'

const systemStatus = ref('checking')
const connectionStatus = ref('Connecting...')
const lastUpdated = ref('never')
let healthCheckInterval = null

const checkSystemHealth = async () => {
  try {
    const health = await machineUseAPI.health()
    systemStatus.value = health.status === 'healthy' ? 'healthy' : 'unhealthy'
    connectionStatus.value = 'Connected'
    lastUpdated.value = formatDistanceToNow(new Date(), { addSuffix: true })
  } catch (error) {
    systemStatus.value = 'unhealthy'
    connectionStatus.value = 'Connection Error'
    lastUpdated.value = formatDistanceToNow(new Date(), { addSuffix: true })
  }
}

onMounted(() => {
  checkSystemHealth()
  healthCheckInterval = setInterval(checkSystemHealth, 10000) // Check every 10 seconds
})

onUnmounted(() => {
  if (healthCheckInterval) {
    clearInterval(healthCheckInterval)
  }
})
</script>