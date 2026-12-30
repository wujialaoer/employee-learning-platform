/** 平台前端统一日期时间与媒体指标格式化工具（统一按 Asia/Shanghai 展示）。 */

const dateTimeFormatter = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
})

/** 将 ISO 8601 UTC 字符串格式化为上海时区 `YYYY/MM/DD HH:mm`；空值返回占位符。 */
export function formatDateTime(value: string | null | undefined, emptyText = '—'): string {
  if (!value) return emptyText
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return dateTimeFormatter.format(date)
}

/** 将视频秒数格式化为 `mm:ss` 或 `hh:mm:ss`。 */
export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) {
    return '—'
  }
  const total = Math.floor(seconds)
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const secs = total % 60
  const mm = String(minutes).padStart(2, '0')
  const ss = String(secs).padStart(2, '0')
  return hours > 0 ? `${hours}:${mm}:${ss}` : `${mm}:${ss}`
}
