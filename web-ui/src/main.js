import { createApp } from 'vue'
import { createPinia } from 'pinia'
import router from './router'
import App from './App.vue'

// Import Skeleton styles
import '@skeletonlabs/skeleton/themes/theme-skeleton.css'
import '@skeletonlabs/skeleton/styles/skeleton.css'
import './assets/app.css'

const app = createApp(App)

app.use(createPinia())
app.use(router)

app.mount('#app')