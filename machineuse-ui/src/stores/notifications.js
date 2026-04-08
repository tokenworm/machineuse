import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useNotificationStore = defineStore('notifications', () => {
  const notifications = ref([])
  let nextId = 1

  const addNotification = (notification) => {
    const id = nextId++
    const newNotification = {
      id,
      type: 'info',
      title: 'Notification',
      message: '',
      duration: 5000,
      ...notification
    }

    notifications.value.push(newNotification)

    // Auto-remove after duration
    if (newNotification.duration > 0) {
      setTimeout(() => {
        removeNotification(id)
      }, newNotification.duration)
    }

    return id
  }

  const removeNotification = (id) => {
    const index = notifications.value.findIndex(n => n.id === id)
    if (index > -1) {
      notifications.value.splice(index, 1)
    }
  }

  const clearAll = () => {
    notifications.value = []
  }

  // Convenience methods
  const success = (title, message, duration = 3000) => {
    return addNotification({ type: 'success', title, message, duration })
  }

  const error = (title, message, duration = 5000) => {
    return addNotification({ type: 'error', title, message, duration })
  }

  const warning = (title, message, duration = 4000) => {
    return addNotification({ type: 'warning', title, message, duration })
  }

  const info = (title, message, duration = 3000) => {
    return addNotification({ type: 'info', title, message, duration })
  }

  return {
    notifications,
    addNotification,
    removeNotification,
    clearAll,
    success,
    error,
    warning,
    info
  }
})