<template>
  <div class="fixed top-4 right-4 z-50 space-y-2">
    <div
      v-for="notification in notifications"
      :key="notification.id"
      :class="[
        'p-4 rounded-lg shadow-lg max-w-sm border transform transition-all duration-300',
        getNotificationClasses(notification.type)
      ]"
    >
      <div class="flex items-start space-x-3">
        <i :class="getNotificationIcon(notification.type)" class="text-lg"></i>
        <div class="flex-1">
          <h4 class="font-semibold">{{ notification.title }}</h4>
          <p class="text-sm opacity-90">{{ notification.message }}</p>
        </div>
        <button
          @click="removeNotification(notification.id)"
          class="text-current opacity-70 hover:opacity-100"
        >
          <i class="fa-solid fa-times"></i>
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useNotificationStore } from '../stores/notifications'

const notificationStore = useNotificationStore()
const notifications = notificationStore.notifications

const getNotificationClasses = (type) => {
  const classes = {
    success: 'bg-success-500 text-white border-success-600',
    error: 'bg-error-500 text-white border-error-600',
    warning: 'bg-warning-500 text-white border-warning-600',
    info: 'bg-primary-500 text-white border-primary-600'
  }
  return classes[type] || classes.info
}

const getNotificationIcon = (type) => {
  const icons = {
    success: 'fa-solid fa-check-circle',
    error: 'fa-solid fa-exclamation-circle',
    warning: 'fa-solid fa-exclamation-triangle',
    info: 'fa-solid fa-info-circle'
  }
  return icons[type] || icons.info
}

const removeNotification = (id) => {
  notificationStore.removeNotification(id)
}
</script>