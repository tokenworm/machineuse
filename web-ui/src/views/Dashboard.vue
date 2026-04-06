<template>
  <div class="p-6 space-y-6">
    <!-- Page Header -->
    <div class="flex items-center justify-between">
      <div>
        <h1 class="text-3xl font-bold text-surface-900-50-token">Dashboard</h1>
        <p class="text-surface-600-300-token mt-1">
          Overview of your Machineuse cluster
        </p>
      </div>
      <div class="flex items-center space-x-3">
        <button
          @click="refreshData"
          :disabled="loading"
          class="btn variant-filled-primary"
        >
          <i class="fa-solid fa-refresh" :class="{ 'spinner': loading }"></i>
          <span>Refresh</span>
        </button>
        <router-link to="/instances" class="btn variant-filled-secondary">
          <i class="fa-solid fa-plus"></i>
          <span>New Instance</span>
        </router-link>
      </div>
    </div>

    <!-- Stats Cards -->
    <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
      <StatCard
        title="Total Instances"
        :value="stats.totalInstances"
        icon="fa-solid fa-cube"
        color="primary"
        :loading="loading"
      />
      <StatCard
        title="Running Instances"
        :value="stats.runningInstances"
        icon="fa-solid fa-play"
        color="success"
        :loading="loading"
      />
      <StatCard
        title="Worker Nodes"
        :value="stats.workerNodes"
        icon="fa-solid fa-server"
        color="secondary"
        :loading="loading"
      />
      <StatCard
        title="Cluster CPU"
        :value="`${stats.clusterCpu}%`"
        icon="fa-solid fa-microchip"
        :color="getCpuColor(stats.clusterCpu)"
        :loading="loading"
      />
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <!-- Recent Activity -->
      <div class="card p-6">
        <h2 class="text-xl font-semibold mb-4 flex items-center">
          <i class="fa-solid fa-clock-rotate-left text-primary-500 mr-2"></i>
          Recent Activity
        </h2>
        <div class="space-y-3">
          <div
            v-for="activity in recentActivity"
            :key="activity.id"
            class="flex items-center space-x-3 p-3 rounded-lg bg-surface-100-800-token"
          >
            <div
              :class="[
                'w-8 h-8 rounded-full flex items-center justify-center text-sm',
                getActivityColor(activity.type)
              ]"
            >
              <i :class="getActivityIcon(activity.type)"></i>
            </div>
            <div class="flex-1">
              <p class="text-sm font-medium">{{ activity.message }}</p>
              <p class="text-xs text-surface-500">{{ formatTime(activity.timestamp) }}</p>
            </div>
          </div>
        </div>
      </div>

      <!-- System Resources -->
      <div class="card p-6">
        <h2 class="text-xl font-semibold mb-4 flex items-center">
          <i class="fa-solid fa-chart-line text-primary-500 mr-2"></i>
          System Resources
        </h2>
        <div class="space-y-4">
          <ResourceBar
            label="CPU Usage"
            :value="stats.clusterCpu"
            :max="100"
            color="primary"
          />
          <ResourceBar
            label="Memory Usage"
            :value="stats.clusterMemory"
            :max="100"
            color="secondary"
          />
          <ResourceBar
            label="Storage Usage"
            :value="stats.storageUsage"
            :max="100"
            color="tertiary"
          />
        </div>
      </div>
    </div>

    <!-- Instance Distribution -->
    <div class="card p-6">
      <h2 class="text-xl font-semibold mb-4 flex items-center">
        <i class="fa-solid fa-sitemap text-primary-500 mr-2"></i>
        Instance Distribution
      </h2>
      <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        <div
          v-for="node in nodeStats"
          :key="node.nodeId"
          class="border border-surface-300-600-token rounded-lg p-4"
        >
          <div class="flex items-center justify-between mb-2">
            <h3 class="font-medium">{{ node.nodeId }}</h3>
            <span
              :class="[
                'px-2 py-1 rounded-full text-xs font-medium',
                node.status === 'healthy' ? 'bg-success-500/20 text-success-500' : 'bg-error-500/20 text-error-500'
              ]"
            >
              {{ node.status }}
            </span>
          </div>
          <div class="space-y-2 text-sm">
            <div class="flex justify-between">
              <span class="text-surface-600-300-token">Instances:</span>
              <span class="font-medium">{{ node.instances }}</span>
            </div>
            <div class="flex justify-between">
              <span class="text-surface-600-300-token">CPU:</span>
              <span class="font-medium">{{ node.cpu }}%</span>
            </div>
            <div class="flex justify-between">
              <span class="text-surface-600-300-token">Memory:</span>
              <span class="font-medium">{{ node.memory }}%</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { formatDistanceToNow } from 'date-fns'
import { machineUseAPI } from '../utils/api'
import StatCard from '../components/StatCard.vue'
import ResourceBar from '../components/ResourceBar.vue'

const loading = ref(false)

const stats = ref({
  totalInstances: 0,
  runningInstances: 0,
  workerNodes: 0,
  clusterCpu: 0,
  clusterMemory: 0,
  storageUsage: 0
})

const recentActivity = ref([])
const nodeStats = ref([])

const getCpuColor = (usage) => {
  if (usage < 50) return 'success'
  if (usage < 80) return 'warning'
  return 'error'
}

const getActivityColor = (type) => {
  const colors = {
    create: 'bg-success-500 text-white',
    delete: 'bg-error-500 text-white',
    start: 'bg-primary-500 text-white',
    stop: 'bg-warning-500 text-white',
    snapshot: 'bg-secondary-500 text-white'
  }
  return colors[type] || 'bg-surface-500 text-white'
}

const getActivityIcon = (type) => {
  const icons = {
    create: 'fa-solid fa-plus',
    delete: 'fa-solid fa-trash',
    start: 'fa-solid fa-play',
    stop: 'fa-solid fa-stop',
    snapshot: 'fa-solid fa-camera'
  }
  return icons[type] || 'fa-solid fa-circle'
}

const formatTime = (timestamp) => {
  return formatDistanceToNow(new Date(timestamp), { addSuffix: true })
}

const refreshData = async () => {
  loading.value = true

  try {
    const [healthData, nodesData, metricsData] = await Promise.all([
      machineUseAPI.health(),
      machineUseAPI.nodes.list(),
      machineUseAPI.metrics.cluster(24)
    ])

    stats.value = {
      totalInstances: healthData.instances_count || 0,
      runningInstances: healthData.running_instances || 0,
      workerNodes: nodesData.length || 0,
      clusterCpu: Math.round(metricsData.cluster_summary?.cpu?.cluster_mean || 0),
      clusterMemory: Math.round(metricsData.cluster_summary?.memory?.cluster_mean || 0),
      storageUsage: Math.round(metricsData.cluster_summary?.disk?.cluster_mean || 0)
    }

    nodeStats.value = nodesData.map(node => ({
      nodeId: node.node_id,
      status: node.status,
      instances: node.instance_count || 0,
      cpu: Math.round(node.current_load?.cpu_percent || 0),
      memory: Math.round(node.current_load?.memory_percent || 0)
    }))

    // Mock recent activity (in a real app, this would come from an API)
    recentActivity.value = [
      {
        id: 1,
        type: 'create',
        message: 'Created new instance inst_001',
        timestamp: new Date(Date.now() - 300000) // 5 minutes ago
      },
      {
        id: 2,
        type: 'start',
        message: 'Started instance inst_002',
        timestamp: new Date(Date.now() - 600000) // 10 minutes ago
      },
      {
        id: 3,
        type: 'snapshot',
        message: 'Created snapshot for inst_003',
        timestamp: new Date(Date.now() - 900000) // 15 minutes ago
      }
    ]

  } catch (error) {
    console.error('Failed to refresh data:', error)
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  refreshData()
})
</script>