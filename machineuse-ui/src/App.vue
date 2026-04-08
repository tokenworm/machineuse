<template>
  <div class="h-full bg-surface-50-900-token">
    <!-- App Shell -->
    <AppShell>
      <!-- Header -->
      <svelte:fragment slot="header">
        <AppBar gridColumns="grid-cols-3" slotDefault="place-self-center" slotTrail="place-content-end">
          <svelte:fragment slot="lead">
            <div class="flex items-center space-x-4">
              <button
                class="btn-icon btn-icon-sm variant-soft-primary lg:hidden"
                @click="sidebarOpen = !sidebarOpen"
              >
                <i class="fa-solid fa-bars text-xl"></i>
              </button>
              <strong class="text-xl uppercase">Machineuse</strong>
            </div>
          </svelte:fragment>

          <div class="flex items-center space-x-2">
            <SystemStatusIndicator />
          </div>

          <svelte:fragment slot="trail">
            <div class="flex items-center space-x-2">
              <LightSwitch />
              <button class="btn variant-soft-surface">
                <i class="fa-solid fa-user"></i>
                <span>Admin</span>
              </button>
            </div>
          </svelte:fragment>
        </AppBar>
      </svelte:fragment>

      <!-- Sidebar -->
      <svelte:fragment slot="sidebarLeft">
        <div class="hidden lg:block w-64 bg-surface-100-800-token border-r border-surface-300-600-token">
          <NavigationSidebar />
        </div>
      </svelte:fragment>

      <!-- Mobile Sidebar Overlay -->
      <div
        v-if="sidebarOpen"
        class="lg:hidden fixed inset-0 z-50 bg-black bg-opacity-50"
        @click="sidebarOpen = false"
      >
        <div class="w-64 h-full bg-surface-100-800-token" @click.stop>
          <NavigationSidebar @navigate="sidebarOpen = false" />
        </div>
      </div>

      <!-- Main Content -->
      <div class="h-full overflow-y-auto scrollbar-thin">
        <router-view />
      </div>
    </AppShell>

    <!-- Notifications -->
    <NotificationToast />
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { AppShell, AppBar, LightSwitch } from '@skeletonlabs/skeleton'
import NavigationSidebar from './components/NavigationSidebar.vue'
import SystemStatusIndicator from './components/SystemStatusIndicator.vue'
import NotificationToast from './components/NotificationToast.vue'

const sidebarOpen = ref(false)
</script>

<style scoped>
/* Add any component-specific styles here */
</style>