import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import { ConfigProvider, Dropdown, Menu } from 'ant-design-vue'
import 'ant-design-vue/dist/reset.css'
import './styles/app.css'
import App from './App.vue'
import Home from './views/Home.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'Home', component: Home },
    { path: '/result', name: 'Result', component: () => import('./views/Result.vue') },
    { path: '/:pathMatch(.*)*', redirect: '/' }
  ],
  scrollBehavior() {
    return { top: 0 }
  }
})

const app = createApp(App)

app.use(router)
app.use(ConfigProvider).use(Dropdown).use(Menu)

app.mount('#app')
