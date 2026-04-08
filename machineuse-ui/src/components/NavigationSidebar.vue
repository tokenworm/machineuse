<template>
  <nav class="h-full flex flex-col">
    <!-- Logo Section -->
    <div class="p-4 border-b border-surface-300-600-token">
      <div class="flex items-center space-x-3">
        <div class="w-8 h-8 bg-primary-500 rounded-lg flex items-center justify-center">
          <i class="fa-solid fa-cube text-white text-sm"></i>
        </div>
        <div>
          <h2 class="font-semibold text-lg">Machineuse</h2>
          <p class="text-xs text-surface-500">Container Manager</p>
        </div>
      </div>
    </div>

    <!-- Navigation Items -->
    <div class="flex-1 overflow-y-auto scrollbar-thin p-4">
      <ul class="space-y-2">
        <li v-for="route in navigationRoutes" :key="route.name">
          <router-link
            :to="route.path"
            :class="[
              'flex items-center space-x-3 px-3 py-2 rounded-lg transition-colors',
              isActiveRoute(route.name)
                ? 'bg-primary-500 text-white'
                : 'text-surface-700-200-token hover:bg-surface-200-700-token'
            ]"
            @click="$emit('navigate')"
          >
            <i :class="route.meta.icon"></i>
            <span class="font-medium">{{ route.meta.title }}</span>
          </router-link>
        </li>
      </ul>

      <!-- Quick Stats -->
      <div class="mt-8 space-y-3">
        <h3 class="text-sm font-semibold text-surface-600-300-token uppercase tracking-wider">
          Quick Stats
        </h3>
        <div class="space-y-2">
          <div class="flex items-center justify-between">
            <span class="text-sm text-surface-600-300-token">Active Instances</span>
            <span class="text-sm font-semibold text-success-500">{{ stats.activeInstances }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-sm text-surface-600-300-token">Worker Nodes</span>
            <span class="text-sm font-semibold text-primary-500">{{ stats.workerNodes }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-sm text-surface-600-300-token">CPU Usage</span>
            <span class="text-sm font-semibold" :class="getCpuUsageColor(stats.cpuUsage)">
              {{ stats.cpuUsage }}%
            </span>
          </div>
        </div>
      </div>
    </div>

    <!-- Footer -->
    <div class="p-4 border-t border-surface-300-600-token">
      <div class="text-xs text-surface-500 text-center">
        <p>Machineuse v2.0</p>
        <p>Built with Vue & Skeleton</p>
      </div>
    </div>
  </nav>
</template>

<script setup>
import { computed, ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { machineUseAPI } from '../utils/api'

defineEmits(['navigate'])

const route = useRoute()

const navigationRoutes = [
  { path: '/', name: 'Dashboard', meta: { title: 'Dashboard', icon: 'fa-solid fa-chart-line' } },
  { path: '/instances', name: 'Instances', meta: { title: 'Instances', icon: 'fa-solid fa-cube' } },
  { path: '/nodes', name: 'Nodes', meta: { title: 'Nodes', icon: 'fa-solid fa-server' } },
  { path: '/metrics', name: 'Metrics', meta: { title: 'Metrics', icon: 'fa-solid fa-chart-bar' } },
  { path: '/snapshots', name: 'Snapshots', meta: { title: 'Snapshots', icon: 'fa-solid fa-camera' } },
  { path: '/settings', name: 'Settings', meta: { title: 'Settings', icon: 'fa-solid fa-cog' } }
]

const stats = ref({
  activeInstances: 0,
  workerNodes: 0,
  cpuUsage: 0
})

const isActiveRoute = (routeName) => {
  return route.name === routeName
}

const getCpuUsageColor = (usage) => {
  if (usage < 50) return 'text-success-500'
  if (usage < 80) return 'text-warning-500'
  return 'text-error-500'
}

const loadStats = async () => {
  try {
    const [healthData, nodesData] = await Promise.all([
      machineUseAPI.health(),
      machineUseAPI.nodes.list()
    ])

    stats.value = {
      activeInstances: healthData.running_instances || 0,
      workerNodes: nodesData.length || 0,
      cpuUsage: Math.round(healthData.cpu_usage || 0)
    }
  } catch (error) {
    console.error('Failed to load stats:', error)
  }
}

onMounted(() => {
  loadStats()
  // Refresh stats every 30 seconds
  setInterval(loadStats, 30000)
})
</script>