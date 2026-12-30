import 'element-plus/dist/index.css'
import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
import { registerElementPlus } from './plugins/elementPlus'
import router from './router'
import './styles/tokens.css'
import './styles/main.css'
import './styles/ui.css'

const app = createApp(App)
app.use(createPinia())
app.use(router)
registerElementPlus(app)
app.mount('#app')
