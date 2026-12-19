import { defineConfig, type Plugin } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'path'
import { existsSync, readFileSync } from 'fs'

// JS API 2.0 安全密钥保存在 backend/.env，由本地代理转发，不进入前端产物
function readSecurityCode(): string {
  const envPath = resolve(__dirname, '../backend/.env')
  if (!existsSync(envPath)) return ''
  const match = readFileSync(envPath, 'utf8').match(/^AMAP_JS_SECURITY_CODE=(.+)$/m)
  return match?.[1]?.trim() || ''
}

const securityCode = readSecurityCode()
const AMAP_PREFIX = '/_AMapService'

function forwardToAmap(path: string): string {
  const request = new URL(path, 'http://localhost')
  request.searchParams.set('jscode', securityCode)
  return request.pathname.slice(AMAP_PREFIX.length) + request.search
}

const amapLocalPlugin = (): Plugin => ({
  name: 'amap-local-security-proxy',
  transformIndexHtml() {
    if (!securityCode) return []
    return [
      {
        tag: 'script',
        children: `window._AMapSecurityConfig = { serviceHost: location.origin + "${AMAP_PREFIX}" };`,
        injectTo: 'head-prepend'
      }
    ]
  }
})

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue(), amapLocalPlugin()],
  resolve: {
    alias: {
      '@': resolve(__dirname, 'src')
    }
  },
  server: {
    port: 5173,
    proxy: {
      ...(securityCode
        ? {
            [`${AMAP_PREFIX}/v4/map/styles`]: {
              target: 'https://webapi.amap.com',
              changeOrigin: true,
              rewrite: forwardToAmap
            },
            [AMAP_PREFIX]: {
              target: 'https://restapi.amap.com',
              changeOrigin: true,
              rewrite: forwardToAmap
            }
          }
        : {}),
      '/api': {
        target: 'http://127.0.0.1:8001',
        changeOrigin: true
      }
    }
  }
})
