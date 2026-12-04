import type { GlobalThemeOverrides } from 'naive-ui'

/**
 * 从 CSS 自定义属性动态生成 Naive UI 主题覆盖。
 *
 * 不再维护两套硬编码色值（dark 一套在 naive-ui.ts、light 一套在 App.vue）。
 * 主题切换只需改 data-theme 属性，Naive UI 自动跟随 CSS 变量。
 */
function cssVar(name: string): string {
  if (typeof document === 'undefined') return ''
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

export function buildNaiveTheme(): GlobalThemeOverrides {
  const primary = cssVar('--color-primary-500')
  const primaryHover = cssVar('--color-primary-400')
  const primaryPressed = cssVar('--color-primary-600')
  const primarySoft = cssVar('--color-primary-soft')

  const success = cssVar('--color-success-500')
  const successHover = cssVar('--color-success-400')
  const successSoft = cssVar('--color-success-100') + '33' // ~20% opacity

  const warning = cssVar('--color-warning-500')
  const warningHover = cssVar('--color-warning-400')
  const warningSoft = cssVar('--color-warning-100') + '33'

  const error = cssVar('--color-error-500')
  const errorHover = cssVar('--color-error-400')
  const errorSoft = cssVar('--color-error-100') + '33'

  const info = cssVar('--color-primary-400') || '#2dd4bf'
  const infoSoft = primarySoft

  const text1 = cssVar('--color-text-primary')
  const text2 = cssVar('--color-text-secondary')
  const text3 = cssVar('--color-text-tertiary')
  const textDisabled = cssVar('--color-text-disabled')
  const textPlaceholder = cssVar('--color-text-placeholder')

  const baseBg = cssVar('--color-bg-primary')
  const bodyBg = cssVar('--color-bg-app')
  const cardBg = cssVar('--color-bg-panel')
  const panelSoft = cssVar('--color-bg-panel-soft')
  const modalBg = cssVar('--color-bg-elevated')
  const popoverBg = cssVar('--color-bg-elevated')
  const inputBg = cssVar('--color-bg-input')
  const inputFocus = cssVar('--color-bg-input-hover')

  const borderDefault = cssVar('--color-border-default')
  const borderSubtle = cssVar('--color-border-secondary')
  const borderFocus = cssVar('--color-border-focus')
  const divider = cssVar('--color-border-secondary')

  const focusRing = `0 0 0 3px ${primarySoft}`

  return {
    common: {
      primaryColor: primary,
      primaryColorHover: primaryHover,
      primaryColorPressed: primaryPressed,
      primaryColorSuppl: primaryPressed,

      infoColor: info,
      infoColorHover: primaryHover,
      infoColorPressed: primaryPressed,

      successColor: success,
      successColorHover: successHover,
      successColorPressed: cssVar('--color-success-600'),

      warningColor: warning,
      warningColorHover: warningHover,
      warningColorPressed: cssVar('--color-warning-600'),

      errorColor: error,
      errorColorHover: errorHover,
      errorColorPressed: cssVar('--color-error-600'),

      textColorBase: text1,
      textColor1: text1,
      textColor2: text2,
      textColor3: text3,

      baseColor: baseBg,
      bodyColor: bodyBg,
      cardColor: cardBg,
      modalColor: modalBg,
      popoverColor: popoverBg,

      borderColor: borderDefault,
      dividerColor: divider,

      borderRadius: '8px',
      borderRadiusSmall: '6px',

      boxShadow1: cssVar('--shadow-sm'),
      boxShadow2: cssVar('--shadow-md'),
      boxShadow3: cssVar('--shadow-lg'),
    },

    Input: {
      color: inputBg,
      colorFocus: inputFocus,
      textColor: text1,
      placeholderColor: textPlaceholder,
      border: `1px solid ${borderDefault}`,
      borderHover: `1px solid ${borderFocus}`,
      borderFocus: `1px solid ${primary}`,
      boxShadowFocus: focusRing,
      borderRadius: '8px',
    },

    Select: {
      peers: {
        InternalSelection: {
          color: inputBg,
          colorActive: inputFocus,
          textColor: text1,
          placeholderColor: textPlaceholder,
          border: `1px solid ${borderDefault}`,
          borderHover: `1px solid ${borderFocus}`,
          borderActive: `1px solid ${primary}`,
          borderFocus: `1px solid ${primary}`,
          boxShadowActive: focusRing,
          boxShadowFocus: focusRing,
          borderRadius: '8px',
        },
        InternalSelectMenu: {
          color: cardBg,
          optionColorActive: primarySoft,
          optionTextColor: text1,
          optionTextColorActive: primaryPressed,
          borderRadius: '8px',
          boxShadow: cssVar('--shadow-lg'),
        } as any,
      },
    },

    Button: {
      colorPrimary: primary,
      colorHoverPrimary: primaryHover,
      colorPressedPrimary: primaryPressed,
      colorFocusPrimary: primary,
      textColor: text1,
      textColorHover: primary,
      border: `1px solid ${borderDefault}`,
      borderHover: `1px solid ${primary}`,
      rippleColor: primarySoft,
    },

    Dialog: {
      color: modalBg,
      textColor: text1,
      titleTextColor: text1,
      boxShadow: cssVar('--shadow-2xl'),
      borderRadius: '12px',
    },

    Card: {
      color: cardBg,
      colorModal: modalBg,
      colorTarget: cssVar('--color-bg-tertiary'),
      textColor: text1,
      titleTextColor: text1,
      borderColor: borderSubtle,
      borderRadius: '12px',
    },

    Dropdown: {
      color: cardBg,
      optionColorActive: primarySoft,
      optionTextColor: text1,
      optionTextColorActive: primaryPressed,
      borderRadius: '8px',
    },

    Tooltip: {
      color: cssVar('--color-bg-elevated') || cardBg,
      textColor: text1,
      boxShadow: cssVar('--shadow-lg'),
    },

    Popover: {
      color: popoverBg,
      textColor: text1,
      boxShadow: cssVar('--shadow-xl'),
    },

    Tabs: {
      tabTextColorLine: text3,
      tabTextColorActiveLine: primary,
      barColor: primary,
      tabColorSegment: panelSoft,
      tabTextColorSegment: text3,
      tabTextColorHoverSegment: text2,
      tabTextColorActiveSegment: text1,
    },

    Switch: {
      railColorActive: primary,
    },

    Message: {
      colorInfo: infoSoft,
      colorSuccess: successSoft,
      colorWarning: warningSoft,
      colorError: errorSoft,
      textColorInfo: info,
      textColorSuccess: success,
      textColorWarning: warning,
      textColorError: error,
      borderRadius: '8px',
    },

    Menu: {
      itemTextColor: text2,
      itemTextColorHover: text1,
      itemTextColorActive: primary,
      itemColorHover: primarySoft,
      itemColorActive: primarySoft,
      arrowColor: text2,
      arrowColorHover: text1,
      arrowColorActive: primary,
    },

    Drawer: {
      color: cardBg,
      textColor: text1,
      titleTextColor: text1,
      boxShadow: cssVar('--shadow-xl'),
    },
  }
}
