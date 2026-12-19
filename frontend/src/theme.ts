import type { ThemeConfig } from 'ant-design-vue/es/config-provider/context'

// ant-design-vue 主题令牌，与 Apple 风格设计令牌保持一致
export const wgTheme: ThemeConfig = {
  token: {
    colorPrimary: '#0071E3',
    colorInfo: '#0071E3',
    colorText: '#1D1D1F',
    colorTextSecondary: '#424245',
    colorTextTertiary: '#6E6E73',
    colorTextPlaceholder: '#A1A1A6',
    colorBorder: 'rgba(0,0,0,.12)',
    colorBorderSecondary: 'rgba(0,0,0,.06)',
    colorBgContainer: '#FFFFFF',
    colorBgLayout: '#F5F5F7',
    colorFillTertiary: '#F5F5F7',
    colorWarning: '#B25000',
    colorSuccess: '#1D7A35',
    colorError: '#D70015',
    borderRadius: 10,
    borderRadiusLG: 14,
    controlHeight: 36,
    fontFamily:
      '-apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "PingFang SC", "Helvetica Neue", "Microsoft YaHei", sans-serif',
    boxShadow: '0 1px 2px rgba(0,0,0,.04)',
    boxShadowSecondary: '0 12px 40px rgba(0,0,0,.16), 0 2px 8px rgba(0,0,0,.06)'
  },
  components: {
    Button: { borderRadius: 999, borderRadiusSM: 999 },
    Input: { borderRadius: 10 }
  } as any
}
