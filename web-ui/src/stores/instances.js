import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { machineUseAPI } from '../utils/api'

export const useInstancesStore = defineStore('instances', () => {
  const instances = ref([])
  const loading = ref(false)
  const error = ref(null)

  // Computed properties
  const runningInstances = computed(() =>
    instances.value.filter(instance => instance.status === 'running')
  )

  const stoppedInstances = computed(() =>
    instances.value.filter(instance => instance.status === 'stopped')
  )

  const totalInstances = computed(() => instances.value.length)

  const instancesByNode = computed(() => {
    const nodeMap = {}
    instances.value.forEach(instance => {
      const nodeId = instance.node_id || 'unassigned'
      if (!nodeMap[nodeId]) {
        nodeMap[nodeId] = []
      }
      nodeMap[nodeId].push(instance)
    })
    return nodeMap
  })

  // Actions
  const fetchInstances = async () => {
    loading.value = true
    error.value = null

    try {
      const data = await machineUseAPI.instances.list()
      instances.value = data || []
    } catch (err) {
      error.value = err.message || 'Failed to fetch instances'
      console.error('Error fetching instances:', err)
    } finally {
      loading.value = false
    }
  }

  const createInstance = async (config) => {
    try {
      const instance = await machineUseAPI.instances.create(config)
      instances.value.push(instance)
      return instance
    } catch (err) {
      error.value = err.message || 'Failed to create instance'
      throw err
    }
  }

  const deleteInstance = async (instanceId) => {
    try {
      await machineUseAPI.instances.delete(instanceId)
      const index = instances.value.findIndex(i => i.instance_id === instanceId)
      if (index > -1) {
        instances.value.splice(index, 1)
      }
    } catch (err) {
      error.value = err.message || 'Failed to delete instance'
      throw err
    }
  }

  const startInstance = async (instanceId) => {
    try {
      await machineUseAPI.instances.start(instanceId)
      const instance = instances.value.find(i => i.instance_id === instanceId)
      if (instance) {
        instance.status = 'running'
        instance.started_at = new Date().toISOString()
      }
    } catch (err) {
      error.value = err.message || 'Failed to start instance'
      throw err
    }
  }

  const stopInstance = async (instanceId) => {
    try {
      await machineUseAPI.instances.stop(instanceId)
      const instance = instances.value.find(i => i.instance_id === instanceId)
      if (instance) {
        instance.status = 'stopped'
        instance.stopped_at = new Date().toISOString()
      }
    } catch (err) {
      error.value = err.message || 'Failed to stop instance'
      throw err
    }
  }

  const createSnapshot = async (instanceId) => {
    try {
      const snapshot = await machineUseAPI.instances.snapshot(instanceId)
      const instance = instances.value.find(i => i.instance_id === instanceId)
      if (instance) {
        instance.status = 'dormant'
        instance.dormant_at = new Date().toISOString()
      }
      return snapshot
    } catch (err) {
      error.value = err.message || 'Failed to create snapshot'
      throw err
    }
  }

  const reviveInstance = async (instanceId, snapshotId) => {
    try {
      await machineUseAPI.instances.revive(instanceId, snapshotId)
      const instance = instances.value.find(i => i.instance_id === instanceId)
      if (instance) {
        instance.status = 'running'
        instance.started_at = new Date().toISOString()
        instance.dormant_at = null
      }
    } catch (err) {
      error.value = err.message || 'Failed to revive instance'
      throw err
    }
  }

  const getInstanceById = (instanceId) => {
    return instances.value.find(i => i.instance_id === instanceId)
  }

  const updateInstance = (instanceId, updates) => {
    const instance = instances.value.find(i => i.instance_id === instanceId)
    if (instance) {
      Object.assign(instance, updates)
    }
  }

  return {
    // State
    instances,
    loading,
    error,

    // Computed
    runningInstances,
    stoppedInstances,
    totalInstances,
    instancesByNode,

    // Actions
    fetchInstances,
    createInstance,
    deleteInstance,
    startInstance,
    stopInstance,
    createSnapshot,
    reviveInstance,
    getInstanceById,
    updateInstance
  }
})