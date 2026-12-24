// 把现有内置 Vue 页面编译成 plugins/<dir>/ui.js + style.css。
// 生成物只依赖 ui.js 导出默认 Vue 组件；Vue/zui 从宿主的 window.PF 取，不重复打包。
import { build } from 'vite'
import vue from '@vitejs/plugin-vue'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const electronRoot = path.resolve(here, '..')
const workspaceRoot = path.resolve(electronRoot, '..')
const pagesDir = path.join(electronRoot, 'renderer', 'src', 'pages')
const pluginsDir = path.join(workspaceRoot, 'plugin-forge', 'plugins')
const tmpRoot = path.join(os.tmpdir(), 'pf-plugin-ui-build')

const TARGETS = [
  ['ncm_converter', 'NcmPage.vue'],
  ['bilibili_downloader', 'BilibiliPage.vue'],
  ['disk_cleaner', 'DiskCleanerPage.vue'],
  ['markdown_reader', 'MarkdownPage.vue'],
  ['novel_downloader_v2', 'NovelV2Page.vue'],
  ['novel_downloader_v3', 'NovelV3Page.vue'],
  ['manga_downloader', 'MangaDownloaderPage.vue'],
  ['stem_separator', 'StemPage.vue'],
  ['live2d_pet', 'Live2DPetPage.vue'],
]

const RESERVED = new Set([
  'default', 'class', 'function', 'var', 'let', 'const', 'new', 'delete', 'in', 'with',
  'instanceof', 'typeof', 'void', 'this', 'super', 'return', 'if', 'else', 'for',
  'while', 'do', 'switch', 'case', 'break', 'continue', 'throw', 'try', 'catch',
  'finally', 'yield', 'await', 'async', 'enum', 'implements', 'interface', 'package',
  'private', 'protected', 'public', 'static', 'null', 'true', 'false',
])

function namespaceShim(globalName) {
  const lines = [`const N = window.PF[${JSON.stringify(globalName)}];`]
  for (const name of Object.keys(globalName === 'Vue' ? VueExports : zuiExports)) {
    if (/^[A-Za-z_$][A-Za-z0-9_$]*$/.test(name) && !RESERVED.has(name)) {
      lines.push(`export const ${name} = N[${JSON.stringify(name)}];`)
    }
  }
  lines.push('export default N.default || N;')
  return lines.join('\n')
}

const VueExports = await import('vue')
const zuiExports = await import('@kawayilab/zui')

fs.mkdirSync(tmpRoot, { recursive: true })
const vueShim = path.join(tmpRoot, 'vue-shim.mjs')
const zuiShim = path.join(tmpRoot, 'zui-shim.mjs')
fs.writeFileSync(vueShim, namespaceShim('Vue'), 'utf8')
fs.writeFileSync(zuiShim, namespaceShim('Zui'), 'utf8')

for (const [dirName, pageName] of TARGETS) {
  const pagePath = path.join(pagesDir, pageName)
  const pluginDir = path.join(pluginsDir, dirName)
  if (!fs.existsSync(pagePath) || !fs.existsSync(pluginDir)) {
    console.warn(`[skip] ${pageName} / ${dirName}`)
    continue
  }
  const entry = path.join(tmpRoot, `${dirName}-entry.mjs`)
  const outDir = path.join(tmpRoot, `${dirName}-out`)
  fs.writeFileSync(
    entry,
    `import Page from ${JSON.stringify(pagePath.replace(/\\/g, '/'))}\nexport default Page\n`,
    'utf8',
  )
  fs.rmSync(outDir, { recursive: true, force: true })
  await build({
    configFile: false,
    root: electronRoot,
    logLevel: 'error',
    plugins: [vue()],
    resolve: {
      alias: {
        vue: vueShim,
        '@kawayilab/zui': zuiShim,
      },
    },
    build: {
      outDir,
      emptyOutDir: true,
      cssCodeSplit: false,
      minify: false,
      lib: {
        entry,
        formats: ['es'],
        fileName: () => 'ui.js',
      },
      rollupOptions: {
        output: { inlineDynamicImports: true },
      },
    },
  })
  const files = fs.readdirSync(outDir)
  const jsFile = files.find((name) => name.endsWith('.js'))
  if (!jsFile) throw new Error(`${dirName}: ui.js was not generated`)
  fs.copyFileSync(path.join(outDir, jsFile), path.join(pluginDir, 'ui.js'))
  const cssFiles = files.filter((name) => name.endsWith('.css'))
  const stylePath = path.join(pluginDir, 'style.css')
  if (cssFiles.length) {
    fs.writeFileSync(stylePath, cssFiles.map((name) => fs.readFileSync(path.join(outDir, name), 'utf8')).join('\n'), 'utf8')
  } else if (fs.existsSync(stylePath)) {
    fs.rmSync(stylePath)
  }
  const text = fs.readFileSync(path.join(pluginDir, 'ui.js'), 'utf8')
  if (/from\s+["'](?:vue|@kawayilab\/zui)["']/.test(text)) {
    throw new Error(`${dirName}: ui.js still has bare Vue/zui imports`)
  }
  console.log(`[ok] ${dirName} <- ${pageName} (${Math.round(text.length / 1024)} KB${cssFiles.length ? ' + css' : ''})`)
}
