import { createApp } from 'vue'
import * as Vue from 'vue'
import Zui from '@kawayilab/zui'
import * as zuiApi from '@kawayilab/zui'
import '@kawayilab/zui/style.css'
import './styles.css'
import App from './App.vue'
import * as pfApi from './api'
import { notifyError } from './errors'

// 动态插件（plugins/<dir>/ui.js）没有构建步骤，可从这里取 Vue / API 辅助函数；
// 模板里仍可直接使用全局注册的 <z-button>、<z-switch> 等 zui 组件。
window.PF = { ...pfApi, ...zuiApi, Vue, Zui: zuiApi, notifyError }

// 使用与 zui 文档站相同的 Noto Sans SC；界面统一粗体，不使用斜体。
createApp(App).use(Zui, { isBold: true, isItalic: false }).mount('#app')
