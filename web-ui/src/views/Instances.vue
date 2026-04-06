<template>
  <div class="p-6 space-y-6">
    <!-- Page Header -->
    <div class="flex items-center justify-between">
      <div>
        <h1 class="text-3xl font-bold text-surface-900-50-token">Container Instances</h1>
        <p class="text-surface-600-300-token mt-1">
          Manage your browser automation containers
        </p>
      </div>
      <div class="flex items-center space-x-3">
        <button
          @click="refreshInstances"
          :disabled="instancesStore.loading"
          class="btn variant-filled-secondary"
        >
          <i class="fa-solid fa-refresh" :class="{ 'spinner': instancesStore.loading }"></i>
          <span>Refresh</span>
        </button>
        <button
          @click="showCreateModal = true"
          class="btn variant-filled-primary"
        >
          <i class="fa-solid fa-plus"></i>
          <span>Create Instance</span>
        </button>
      </div>
    </div>

    <!-- Summary Cards -->
    <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
      <div class="card p-4">
        <div class="flex items-center space-x-3">
          <div class="w-10 h-10 bg-primary-500/20 text-primary-500 rounded-lg flex items-center justify-center">
            <i class="fa-solid fa-cube"></i>
          </div>
          <div>
            <p class="text-2xl font-bold">{{ instancesStore.totalInstances }}</p>
            <p class="text-sm text-surface-600-300-token">Total Instances</p>
          </div>
        </div>
      </div>
      <div class="card p-4">
        <div class="flex items-center space-x-3">
          <div class="w-10 h-10 bg-success-500/20 text-success-500 rounded-lg flex items-center justify-center">
            <i class="fa-solid fa-play"></i>
          </div>
          <div>
            <p class="text-2xl font-bold">{{ instancesStore.runningInstances.length }}</p>
            <p class="text-sm text-surface-600-300-token">Running</p>
          </div>
        </div>
      </div>
      <div class="card p-4">
        <div class="flex items-center space-x-3">
          <div class="w-10 h-10 bg-surface-500/20 text-surface-500 rounded-lg flex items-center justify-center">
            <i class="fa-solid fa-stop"></i>
          </div>
          <div>
            <p class="text-2xl font-bold">{{ instancesStore.stoppedInstances.length }}</p>
            <p class="text-sm text-surface-600-300-token">Stopped</p>
          </div>
        </div>
      </div>
    </div>

    <!-- Instances Table -->
    <div class="card">
      <div class="p-6 border-b border-surface-300-600-token">
        <h2 class="text-xl font-semibold">Instances</h2>
      </div>

      <div v-if="instancesStore.loading" class="p-6">
        <div class="animate-pulse space-y-4">
          <div v-for="i in 3" :key="i" class="h-16 bg-surface-300-600-token rounded"></div>
        </div>
      </div>

      <div v-else-if="instancesStore.instances.length === 0" class="p-6 text-center">
        <div class="text-surface-500">
          <i class="fa-solid fa-cube text-4xl mb-4"></i>
          <p class="text-lg font-medium mb-2">No instances found</p>
          <p class="text-sm">Create your first container instance to get started.</p>
        </div>
      </div>

      <div v-else class="overflow-x-auto">
        <table class="w-full">
          <thead class="bg-surface-100-800-token">
            <tr>
              <th class="px-6 py-3 text-left text-xs font-medium text-surface-600-300-token uppercase tracking-wider">
                Instance
              </th>
              <th class="px-6 py-3 text-left text-xs font-medium text-surface-600-300-token uppercase tracking-wider">
                Status
              </th>
              <th class="px-6 py-3 text-left text-xs font-medium text-surface-600-300-token uppercase tracking-wider">
                Image
              </th>
              <th class="px-6 py-3 text-left text-xs font-medium text-surface-600-300-token uppercase tracking-wider">
                Node
              </th>
              <th class="px-6 py-3 text-left text-xs font-medium text-surface-600-300-token uppercase tracking-wider">
                Created
              </th>
              <th class="px-6 py-3 text-right text-xs font-medium text-surface-600-300-token uppercase tracking-wider">
                Actions
              </th>
            </tr>
          </thead>
          <tbody class="divide-y divide-surface-300-600-token">
            <tr
              v-for="instance in instancesStore.instances"
              :key="instance.instance_id"
              class="hover:bg-surface-50-900-token"
            >
              <td class="px-6 py-4 whitespace-nowrap">
                <div class="flex items-center">
                  <div class="flex-shrink-0 h-10 w-10">
                    <div class="h-10 w-10 rounded-lg bg-primary-500/20 flex items-center justify-center">
                      <i class="fa-solid fa-cube text-primary-500"></i>
                    </div>
                  </div>
                  <div class="ml-4">
                    <div class="text-sm font-medium">{{ instance.instance_id }}</div>
                    <div class="text-sm text-surface-500">{{ instance.instance_key }}</div>
                  </div>
                </div>
              </td>
              <td class="px-6 py-4 whitespace-nowrap">
                <span :class="getStatusClasses(instance.status)" class="px-2 py-1 rounded-full text-xs font-medium">
                  {{ instance.status }}
                </span>
              </td>
              <td class="px-6 py-4 whitespace-nowrap text-sm">
                {{ instance.image }}
              </td>
              <td class="px-6 py-4 whitespace-nowrap text-sm">
                {{ instance.node_id || 'Unassigned' }}
              </td>
              <td class="px-6 py-4 whitespace-nowrap text-sm text-surface-500">
                {{ formatDate(instance.created_at) }}
              </td>
              <td class="px-6 py-4 whitespace-nowrap text-right text-sm space-x-2">
                <button
                  v-if="instance.status === 'stopped'"
                  @click="startInstance(instance.instance_id)"
                  class="btn-icon btn-icon-sm variant-filled-success"
                  title="Start"
                >
                  <i class="fa-solid fa-play"></i>
                </button>
                <button
                  v-if="instance.status === 'running'"
                  @click="stopInstance(instance.instance_id)"
                  class="btn-icon btn-icon-sm variant-filled-warning"
                  title="Stop"
                >
                  <i class="fa-solid fa-stop"></i>
                </button>
                <button
                  @click="deleteInstance(instance.instance_id)"
                  class="btn-icon btn-icon-sm variant-filled-error"
                  title="Delete"
                >
                  <i class="fa-solid fa-trash"></i>
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Create Instance Modal -->
    <div v-if="showCreateModal" class="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <div class="bg-surface-100-800-token rounded-lg p-6 max-w-md w-full mx-4">
        <h3 class="text-lg font-semibold mb-4">Create New Instance</h3>
        <form @submit.prevent="createInstance" class="space-y-4">
          <div>
            <label class="block text-sm font-medium mb-1">Image</label>
            <select v-model="newInstance.image" class="select" required>
              <option value="">Select an image</option>
              <option value="ubuntu:22.04">Ubuntu 22.04</option>
              <option value="ubuntu:20.04">Ubuntu 20.04</option>
            </select>
          </div>
          <div>
            <label class="block text-sm font-medium mb-1">Browser</label>
            <select v-model="newInstance.browser" class="select">
              <option value="chromium">Chromium</option>
              <option value="firefox">Firefox</option>
            </select>
          </div>
          <div class="flex items-center space-x-2">
            <input type="checkbox" v-model="newInstance.installBrowser" class="checkbox" />
            <label class="text-sm">Install browser automatically</label>
          </div>
          <div class="flex justify-end space-x-3 pt-4">
            <button
              type="button"
              @click="showCreateModal = false"
              class="btn variant-ghost-surface"
            >
              Cancel
            </button>
            <button
              type="submit"
              class="btn variant-filled-primary"
              :disabled="creating"
            >
              <span v-if="creating">Creating...</span>
              <span v-else>Create</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { formatDistanceToNow } from 'date-fns'
import { useInstancesStore } from '../stores/instances'
import { useNotificationStore } from '../stores/notifications'

const instancesStore = useInstancesStore()
const notificationStore = useNotificationStore()

const showCreateModal = ref(false)
const creating = ref(false)

const newInstance = ref({
  image: '',
  browser: 'chromium',
  installBrowser: true
})

const getStatusClasses = (status) => {
  const classes = {
    running: 'bg-success-500/20 text-success-500',
    stopped: 'bg-surface-500/20 text-surface-500',
    pending: 'bg-warning-500/20 text-warning-500',
    failed: 'bg-error-500/20 text-error-500',
    dormant: 'bg-secondary-500/20 text-secondary-500'
  }
  return classes[status] || classes.stopped
}

const formatDate = (date) => {
  return formatDistanceToNow(new Date(date), { addSuffix: true })
}

const refreshInstances = () => {
  instancesStore.fetchInstances()
}

const createInstance = async () => {
  creating.value = true
  try {
    const config = {
      image: newInstance.value.image,
      browser: newInstance.value.browser,
      install_browser: newInstance.value.installBrowser
    }

    await instancesStore.createInstance(config)
    notificationStore.success('Instance Created', 'New container instance created successfully')
    showCreateModal.value = false
    newInstance.value = {
      image: '',
      browser: 'chromium',
      installBrowser: true
    }
  } catch (error) {
    notificationStore.error('Creation Failed', 'Failed to create instance')
  } finally {
    creating.value = false
  }
}

const startInstance = async (instanceId) => {
  try {
    await instancesStore.startInstance(instanceId)
    notificationStore.success('Instance Started', `Instance ${instanceId} started successfully`)
  } catch (error) {
    notificationStore.error('Start Failed', 'Failed to start instance')
  }
}

const stopInstance = async (instanceId) => {
  try {
    await instancesStore.stopInstance(instanceId)
    notificationStore.success('Instance Stopped', `Instance ${instanceId} stopped successfully`)
  } catch (error) {
    notificationStore.error('Stop Failed', 'Failed to stop instance')
  }
}

const deleteInstance = async (instanceId) => {
  if (confirm('Are you sure you want to delete this instance?')) {
    try {
      await instancesStore.deleteInstance(instanceId)
      notificationStore.success('Instance Deleted', `Instance ${instanceId} deleted successfully`)
    } catch (error) {
      notificationStore.error('Delete Failed', 'Failed to delete instance')
    }
  }
}

onMounted(() => {
  instancesStore.fetchInstances()
})
</script>