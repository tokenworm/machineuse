<template>
  <div class="card p-6">
    <div class="flex items-center justify-between">
      <div class="flex-1">
        <h3 class="text-sm font-medium text-surface-600-300-token uppercase tracking-wider">
          {{ title }}
        </h3>
        <div class="mt-2">
          <div v-if="loading" class="animate-pulse">
            <div class="h-8 bg-surface-300-600-token rounded w-16"></div>
          </div>
          <div v-else class="text-3xl font-bold" :class="getValueColor()">
            {{ value }}
          </div>
        </div>
      </div>
      <div :class="getIconClasses()">
        <i :class="icon" class="text-xl"></i>
      </div>
    </div>
  </div>
</template>

<script setup>
const props = defineProps({
  title: {
    type: String,
    required: true
  },
  value: {
    type: [String, Number],
    required: true
  },
  icon: {
    type: String,
    required: true
  },
  color: {
    type: String,
    default: 'primary'
  },
  loading: {
    type: Boolean,
    default: false
  }
})

const getValueColor = () => {
  const colors = {
    primary: 'text-primary-500',
    secondary: 'text-secondary-500',
    success: 'text-success-500',
    warning: 'text-warning-500',
    error: 'text-error-500'
  }
  return colors[props.color] || colors.primary
}

const getIconClasses = () => {
  const classes = {
    primary: 'w-12 h-12 bg-primary-500/20 text-primary-500 rounded-lg flex items-center justify-center',
    secondary: 'w-12 h-12 bg-secondary-500/20 text-secondary-500 rounded-lg flex items-center justify-center',
    success: 'w-12 h-12 bg-success-500/20 text-success-500 rounded-lg flex items-center justify-center',
    warning: 'w-12 h-12 bg-warning-500/20 text-warning-500 rounded-lg flex items-center justify-center',
    error: 'w-12 h-12 bg-error-500/20 text-error-500 rounded-lg flex items-center justify-center'
  }
  return classes[props.color] || classes.primary
}
</script>