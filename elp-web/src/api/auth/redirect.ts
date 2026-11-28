/**
 * 站内回跳白名单。
 *
 * 契约来源：《前端页面规划》§4.6、§7.1、§12 第 20 条、§16.10；AGENTS.md §5.4。
 * 规则：只接受站内绝对路径。空串、协议相对地址（`//host`）、带协议的外域地址、
 * `javascript:` 等伪协议、反斜杠、控制字符以及非法百分号编码一律拒绝，
 * 由调用方回退到服务端 `homePath`。本模块是纯函数集合，可脱离 Vue 单独测试。
 */

export const DEFAULT_HOME_PATH = '/employee/dashboard'
export const LOGIN_PATH = '/login'
export const CHANGE_PASSWORD_PATH = '/change-password'

/** 认证页自身不能作为回跳目标，避免登录后立刻回到登录页或改密页形成循环。 */
export const AUTH_ONLY_PATHS: readonly string[] = [LOGIN_PATH, CHANGE_PASSWORD_PATH]

const MAX_LOCATION_LENGTH = 2_048

/** 仅用于把候选地址解析成站内绝对形式；该合成域名不会出现在页面或日志中。 */
const INTERNAL_ORIGIN = 'http://elp.invalid.internal'

/** 控制字符、空白、尖括号、引号、反斜杠、反引号以及 `^|` 一律拒绝。 */
const UNSAFE_CHARACTERS = /[\u0000-\u0020\u007f<>"'`\\^|]/

/** 百分号必须是合法的两位十六进制转义，拒绝 `%zz`、`%2` 之类的残缺编码。 */
const INVALID_PERCENT_ESCAPES = /%(?![0-9a-fA-F]{2})/

/** 任何形态的协议地址或伪协议都不允许出现在回跳地址中。 */
const SCHEME_LIKE = /(?:[a-z][a-z0-9+.-]*:\/\/|(?:javascript|vbscript|data|file|blob|about|ws|wss):)/i

/** 查询串或片段里直接给出 `//host` 或协议地址的参数值一律拒绝。 */
const EXTERNAL_PARAM_VALUE = /[#?&][^=&#]*=(?:\/\/|[a-z][a-z0-9+.-]*:)/i

/** 解码后出现的 `..` 路径段一律拒绝，避免用编码分隔符伪装 traversal。 */
const DOT_DOT_SEGMENT = /(?:^|\/)\.\.(?:\/|$)/

function passesCharacterRules(value: string): boolean {
  if (value.length === 0 || value.length > MAX_LOCATION_LENGTH) return false
  if (!value.startsWith('/')) return false
  if (value.startsWith('//')) return false
  if (UNSAFE_CHARACTERS.test(value)) return false
  if (INVALID_PERCENT_ESCAPES.test(value)) return false
  if (EXTERNAL_PARAM_VALUE.test(value)) return false
  return !SCHEME_LIKE.test(value)
}

/**
 * 判断给定值是否为可安全使用的站内绝对路径。
 * 除字符规则外，还会用 URL 解析器做一次归一化，捕获 `..`、编码绕过等形态。
 */
export function isSafeInternalPath(value: unknown): boolean {
  if (typeof value !== 'string') return false
  if (!passesCharacterRules(value)) return false

  let parsed: URL
  try {
    parsed = new URL(value, INTERNAL_ORIGIN)
  } catch {
    return false
  }
  if (parsed.origin !== INTERNAL_ORIGIN) return false
  if (!parsed.pathname.startsWith('/') || parsed.pathname.startsWith('//')) return false

  let decoded: string
  try {
    decoded = decodeURIComponent(value)
  } catch {
    return false
  }
  if (decoded.length > MAX_LOCATION_LENGTH) return false
  if (!decoded.startsWith('/') || decoded.startsWith('//')) return false
  if (DOT_DOT_SEGMENT.test(pathWithoutQuery(decoded))) return false
  if (EXTERNAL_PARAM_VALUE.test(decoded)) return false
  return !UNSAFE_CHARACTERS.test(decoded) && !SCHEME_LIKE.test(decoded)
}

/** 去掉查询串和片段，取得用于黑名单比较的路径部分。 */
export function pathWithoutQuery(value: string): string {
  const withoutHash = value.split('#')[0] ?? ''
  return withoutHash.split('?')[0] ?? ''
}

function normalizeTrailingSlash(path: string): string {
  if (path.length > 1 && path.endsWith('/')) return path.slice(0, -1)
  return path
}

function firstValue(value: unknown): unknown {
  return Array.isArray(value) ? value[0] : value
}

/**
 * 解析回跳目标。
 *
 * @param value     路由 `redirect` 查询参数原始值（可能是字符串、字符串数组或 undefined）。
 * @param homePath  服务端下发的落地页；同样要通过白名单校验。
 * @param blocked   禁止作为目标的站内路径，默认排除登录页与改密页。
 * @returns         安全站内路径；任何异常输入都回退到校验过的 `homePath`，最终回退 `DEFAULT_HOME_PATH`。
 */
export function resolveRedirectTarget(
  value: unknown,
  homePath: string,
  blocked: readonly string[] = AUTH_ONLY_PATHS,
): string {
  const fallbackCandidate = typeof homePath === 'string' ? homePath.trim() : ''
  const fallback = isSafeInternalPath(fallbackCandidate) ? fallbackCandidate : DEFAULT_HOME_PATH

  const raw = firstValue(value)
  const candidate = typeof raw === 'string' ? raw.trim() : ''
  if (!isSafeInternalPath(candidate)) return fallback

  const targetPath = normalizeTrailingSlash(pathWithoutQuery(candidate))
  const isBlocked = blocked
    .map((item) => normalizeTrailingSlash(pathWithoutQuery(item)))
    .some((item) => item.toLowerCase() === targetPath.toLowerCase())
  if (isBlocked) return fallback

  return candidate
}

/** 强制改密时用于跳转改密页的位置，保留原始站内目标。 */
export interface InternalRedirectLocation {
  path: string
  query: Record<string, string>
}

export function changePasswordLocation(target: string): InternalRedirectLocation {
  const safeTarget = isSafeInternalPath(target) ? target : DEFAULT_HOME_PATH
  return { path: CHANGE_PASSWORD_PATH, query: { redirect: safeTarget } }
}

/** 会话失效后回到登录页的位置，保留原始站内目标。 */
export function loginLocation(target: string): InternalRedirectLocation {
  const safeTarget = isSafeInternalPath(target) ? target : DEFAULT_HOME_PATH
  return { path: LOGIN_PATH, query: { redirect: safeTarget } }
}
