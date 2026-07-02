# Machineuse Web UI

A modern web interface for **[Machineuse](https://github.com/dotcommoners/machineuse)** — distributed container management for browser automation at scale, by [dotcommoners](https://www.dotcommoners.com). Built with Vue 3, Vite, TailwindCSS, and SkeletonUI.

> **Website:** [docs.dotcommoners.com/machineuse](https://docs.dotcommoners.com/machineuse/) · **Docs:** [documentation](https://docs.dotcommoners.com/machineuse/) · **Contact:** contact@dotcommoners.com

## 🚀 Features

- **Dashboard**: Real-time cluster overview with system metrics
- **Instance Management**: Create, start, stop, and delete container instances
- **Node Monitoring**: Monitor worker node health and capacity
- **Metrics & Analytics**: Detailed performance insights and trends
- **Snapshot Management**: Create and manage container snapshots
- **Responsive Design**: Works seamlessly on desktop and mobile
- **Dark Mode**: Built-in dark mode support
- **Real-time Updates**: Live data refresh and notifications

## 🛠️ Tech Stack

- **Frontend Framework**: Vue 3 with Composition API
- **Build Tool**: Vite
- **Styling**: TailwindCSS + SkeletonUI component library
- **State Management**: Pinia
- **Routing**: Vue Router
- **HTTP Client**: Axios
- **Charts**: Chart.js + Vue-ChartJS
- **Icons**: Font Awesome
- **Date Handling**: date-fns

## 📦 Installation

```bash
# Install dependencies
npm install

# Start development server
npm run dev

# Build for production
npm run build

# Preview production build
npm run preview

# Lint code
npm run lint

# Format code
npm run format
```

## 🔧 Configuration

### API Proxy

The development server proxies API requests to the backend:

```javascript
// vite.config.js
server: {
  proxy: {
    '/api': {
      target: 'http://localhost:8000',
      changeOrigin: true
    }
  }
}
```

### Build Output

Production builds are output to `../machineuse/web/` to be served by the FastAPI backend.

### Environment Variables

Create a `.env` file for custom configuration:

```env
VITE_API_BASE_URL=http://localhost:8000
VITE_APP_TITLE=Machineuse
```

## 📁 Project Structure

```
src/
├── components/          # Reusable Vue components
│   ├── NavigationSidebar.vue
│   ├── SystemStatusIndicator.vue
│   ├── NotificationToast.vue
│   ├── StatCard.vue
│   └── ResourceBar.vue
├── views/              # Page components
│   ├── Dashboard.vue
│   ├── Instances.vue
│   ├── Nodes.vue
│   ├── Metrics.vue
│   ├── Snapshots.vue
│   └── Settings.vue
├── stores/             # Pinia state stores
│   ├── notifications.js
│   └── instances.js
├── utils/              # Utility functions
│   └── api.js
├── assets/             # Static assets
│   └── app.css
├── router/             # Vue Router configuration
│   └── index.js
├── App.vue             # Root component
└── main.js             # Application entry point
```

## 🎨 UI Components

### SkeletonUI Integration

The UI uses SkeletonUI components with TailwindCSS for consistent styling:

```vue
<!-- Example usage -->
<template>
  <div class="card p-6">
    <button class="btn variant-filled-primary">
      <i class="fa-solid fa-plus"></i>
      <span>Create Instance</span>
    </button>
  </div>
</template>
```

### Theme Configuration

Themes are configured in `tailwind.config.js`:

```javascript
skeleton({
  themes: {
    preset: ["skeleton", "modern", "crimson"]
  }
})
```

### Custom Styling

Additional styles are defined in `src/assets/app.css`:

- Custom scrollbar styles
- Status indicator animations
- Loading spinners
- Chart containers

## 📊 State Management

### Pinia Stores

The application uses Pinia for state management:

```javascript
// Example store usage
import { useInstancesStore } from '@/stores/instances'

const instancesStore = useInstancesStore()

// Fetch instances
await instancesStore.fetchInstances()

// Access computed properties
console.log(instancesStore.runningInstances)
```

### Notification System

Global notifications are handled by the notification store:

```javascript
import { useNotificationStore } from '@/stores/notifications'

const notifications = useNotificationStore()

// Show notifications
notifications.success('Success!', 'Operation completed')
notifications.error('Error!', 'Something went wrong')
```

## 🔌 API Integration

### API Client

The API client is configured in `src/utils/api.js`:

```javascript
import { machineUseAPI } from '@/utils/api'

// Instance operations
const instances = await machineUseAPI.instances.list()
await machineUseAPI.instances.create(config)
await machineUseAPI.instances.start(instanceId)

// Metrics
const metrics = await machineUseAPI.metrics.cluster(24)
```

### Error Handling

Global error handling is implemented in the API interceptors:

- 401 Unauthorized: Handled automatically
- 5xx Server Errors: Logged and displayed to user
- Network Errors: Graceful fallback behavior

## 🎯 Features in Detail

### Dashboard

- Real-time system overview
- Resource usage indicators
- Recent activity feed
- Instance distribution across nodes
- Quick action buttons

### Instance Management

- Create new container instances
- Start/stop instance controls
- Real-time status updates
- Bulk operations support
- Detailed instance information

### Responsive Design

The UI is fully responsive with:

- Mobile-first design approach
- Collapsible sidebar for mobile
- Touch-friendly controls
- Optimized layouts for all screen sizes

## 🧪 Development

### Component Development

Create new components following the established patterns:

```vue
<template>
  <div class="component-container">
    <!-- Component content -->
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'

// Component logic
</script>
```

### Adding New Views

1. Create the view component in `src/views/`
2. Add the route to `src/router/index.js`
3. Update navigation in `NavigationSidebar.vue`

### API Integration

Follow the established API pattern:

```javascript
// Add to machineUseAPI object
newEndpoint: {
  list: () => api.get('/new-endpoint'),
  create: (data) => api.post('/new-endpoint', data),
  // ... other operations
}
```

## 🚀 Deployment

### Production Build

```bash
npm run build
```

The build output will be placed in `../machineuse/web/` and can be served by the FastAPI backend.

### Docker Integration

The web UI can be included in the Machineuse Docker image:

```dockerfile
# Build web UI
COPY web-ui/ /app/web-ui/
RUN cd /app/web-ui && npm install && npm run build

# The build output is already in /app/machineuse/web/
```

## 🔮 Future Enhancements

- Real-time WebSocket connections for live updates
- Advanced metrics visualizations with custom charts
- User authentication and role-based access control
- Bulk operations for instance management
- Advanced filtering and search capabilities
- Export functionality for metrics and reports
- Mobile app using Capacitor
- PWA support for offline capabilities

## 🤝 Contributing

1. Follow the existing code style and patterns
2. Use TypeScript for new components where beneficial
3. Ensure responsive design for all new features
4. Add appropriate error handling and loading states
5. Update documentation for new features

## 📄 License

This project is part of the Machineuse system and follows the same license terms.