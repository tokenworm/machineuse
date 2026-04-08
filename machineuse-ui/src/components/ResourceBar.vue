<template>
  <div class="space-y-2">
    <div class="flex items-center justify-between">
      <span class="text-sm font-medium text-surface-700-200-token">{{ label }}</span>
      <span class="text-sm font-semibold" :class="getValueColor()">
        {{ value }}{{ unit }}
      </span>
    </div>
    <div class="w-full bg-surface-300-600-token rounded-full h-2">
      <div
        :class="getBarColor()"
        class="h-2 rounded-full transition-all duration-300"
        :style="{ width: `${percentage}%` }"
      ></div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  label: {
    type: String,
    required: true
  },
  value: {
    type: Number,
    required: true
  },
  max: {
    type: Number,
    default: 100
  },
  unit: {
    type: String,
    default: '%'
  },
  color: {
    type: String,
    default: 'primary'
  }
})

const percentage = computed(() => {
  return Math.min((props.value / props.max) * 100, 100)
})

const getValueColor = () => {
  if (props.value < props.max * 0.5) return 'text-success-500'
  if (props.value < props.max * 0.8) return 'text-warning-500'
  return 'text-error-500'
}

const getBarColor = () => {
  const colors = {
    primary: 'bg-primary-500',
    secondary: 'bg-secondary-500',
    tertiary: 'bg-tertiary-500',
    success: 'bg-success-500',
    warning: 'bg-warning-500',
    error: 'bg-error-500'
  }

  // Dynamic color based on percentage
  if (percentage.value < 50) return 'bg-success-500'
  if (percentage.value < 80) return 'bg-warning-500'
  return 'bg-error-500'
}
</script>