import { useConfirm } from '@kawayilab/zui'

const confirm = useConfirm()

function localize(detail) {
  const text = String(detail || '').trim() || '未知错误'
  if (/Could not copy (Chrome|Edge|Firefox).*cookie database/i.test(text)) {
    // yt-dlp 对基于 Chromium 的 Edge / Chrome 共用这段固定英文报错，里面写 Chrome 不代表所选浏览器是 Chrome。
    return '读取浏览器 Cookie 失败：浏览器 Cookie 数据库被占用或无法解密。程序已自动尝试匿名回退但仍未成功；需要登录后的高画质请使用 cookies.txt 文件，或在「Cookie」选项中改用「不使用」。'
  }
  if (/Failed to decrypt with DPAPI/i.test(text)) {
    return '读取浏览器 Cookie 失败：系统无法解密浏览器保存的数据。请先关闭浏览器后重试，或在 Cookie 选项中改用 cookies.txt 文件。'
  }
  if (/HTTP Error 412|risk control|风控/i.test(text)) {
    return 'B 站暂时拒绝了请求，请稍后再试，或使用登录后的 Cookie。'
  }
  if (/Unsupported URL|not a valid URL|Unable to extract|无法解析/i.test(text)) {
    return '无法解析这个链接，请确认它是有效的 B 站视频、番剧或分P链接。'
  }
  if (/Timeout|timed out|超时/i.test(text)) {
    return '网络请求超时，请检查网络连接后重试。'
  }
  if (/ModuleNotFoundError|No module named/i.test(text)) {
    return '缺少必要的运行组件，请重新安装或更新 PluginForge。'
  }
  if (/PermissionError|Access is denied|拒绝访问/i.test(text)) {
    return '没有访问权限，请检查文件是否被占用，或目录权限是否足够。'
  }
  if (/FileNotFoundError|No such file|找不到文件|文件不存在/i.test(text)) {
    return '找不到指定的文件，请检查路径后重试。'
  }
  return text
}

/** 使用 zui Confirm 的「单按钮」alert 提示错误（中文）。 */
export async function notifyError(error) {
  const detail = typeof error === 'string' ? error : (error && error.message) || String(error || '')
  const message = localize(detail)
  try {
    await confirm({
      // 与 zui Confirm 的「单按钮」alert 示例一致：全宽 band 条 + 单个「确认」按钮。
      // 点击遮罩不能关闭，必须明确点「确认」。
      message,
      showCancel: false,
      confirmText: '确认',
      maskClosable: false,
    })
  } catch (_) {
    // Confirm 自身异常时不影响日志显示。
  }
}
