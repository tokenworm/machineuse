import { createRouter, createWebHistory } from 'vue-router'
import Dashboard from '../views/Dashboard.vue'
import Instances from '../views/Instances.vue'
import Nodes from '../views/Nodes.vue'
import Metrics from '../views/Metrics.vue'
import Snapshots from '../views/Snapshots.vue'
import Settings from '../views/Settings.vue'

const routes = [
  {
    path: '/',
    name: 'Dashboard',
    component: Dashboard,
    meta: {
      title: 'Dashboard',
      icon: 'fa-solid fa-chart-line'
    }
  },
  {
    path: '/instances',
    name: 'Instances',
    component: Instances,
    meta: {
      title: 'Container Instances',
      icon: 'fa-solid fa-cube'
    }
  },
  {
    path: '/nodes',
    name: 'Nodes',
    component: Nodes,
    meta: {
      title: 'Worker Nodes',
      icon: 'fa-solid fa-server'
    }
  },
  {
    path: '/metrics',
    name: 'Metrics',
    component: Metrics,
    meta: {
      title: 'Metrics & Analytics',
      icon: 'fa-solid fa-chart-bar'
    }
  },
  {
    path: '/snapshots',
    name: 'Snapshots',
    component: Snapshots,
    meta: {
      title: 'Snapshots',
      icon: 'fa-solid fa-camera'
    }
  },
  {
    path: '/settings',
    name: 'Settings',
    component: Settings,
    meta: {
      title: 'Settings',
      icon: 'fa-solid fa-cog'
    }
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

export default router