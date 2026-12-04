// tailwind.config.js — v4 起本文件不再被自动读取（配置已迁到 src/style.css）
//
// 迁移去向：
//   - theme.extend.colors（cyber / primary / secondary / success / warning / error / gray）
//     → src/style.css 的 @theme inline（值仍走 design-tokens 的 --tw-* 三通道变量）
//   - plugins: [require('daisyui')] 与 daisyui.themes
//     → src/style.css 的 @plugin "daisyui" { themes: synthwave --default, dracula; }
//   - content 扫描：v4 自动检测源文件（.gitignore 感知），无需声明
//
// 如确需重新引入 JS 配置，请在 CSS 里用 @config 指令显式加载它。
export default {}
