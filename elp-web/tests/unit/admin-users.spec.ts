import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createPinia, setActivePinia } from 'pinia'
import { createApp, h, nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import type { ManagedUserDetail, UserOperationLog } from '@/api/admin/users'
import UsersView from '@/pages/admin/UsersView.vue'
import { useUserStore } from '@/stores/user'

const mock = new MockAdapter(apiClient)
const ROLES_URL = '/roles'
const USERS_URL = '/admin/users'
const DETAIL_URL = '/admin/users/user-1'
const LOGS_URL = '/admin/users/user-1/operation-logs'
const XSS_PAYLOAD = '<img src=x onerror="window.attacked=1">'
const ROLES = [
  { code: 'admin', name: '管理员' },
  { code: 'lecturer', name: '讲师' },
  { code: 'employee', name: '员工' },
]
const USER = {
  id: 'user-1',
  username: 'employee1',
  displayName: '学员一',
  status: 'ENABLED' as const,
  roles: [{ code: 'employee' as const, name: '员工' }],
  permissions: ['profile:self', 'course:learn', 'review:create'],
  mustChangePassword: false,
  version: 2,
  createdAt: '2026-11-20T00:00:00Z',
  lastLoginAt: '2026-11-27T00:00:00Z',
}
const LOG: UserOperationLog = {
  id: 'log-1',
  operator: { id: 'admin-1', displayName: '管理员' },
  targetUser: { id: 'user-1', displayName: '学员一' },
  action: 'USER_PROFILE_UPDATE',
  detail: { before: { displayName: XSS_PAYLOAD }, after: { displayName: '学员一' } },
  createdAt: '2026-11-27T01:00:00Z',
}

function ok(data: unknown) {
  return { code: 'OK', message: 'success', data, requestId: 'req_admin_users' }
}

function failure(code: string, message = 'conflict') {
  return { code, message, data: null, requestId: 'req_admin_users_failure' }
}

function listData(items: unknown[] = [USER], total = items.length, page = 1) {
  return { items, total, page, pageSize: 20, totalPages: Math.ceil(total / 20) }
}

function logData(items: UserOperationLog[] = [LOG], total = items.length, page = 1) {
  return { items, total, page, pageSize: 10, totalPages: Math.ceil(total / 10) }
}

function detailData(overrides: Partial<ManagedUserDetail> = {}): ManagedUserDetail {
  return { ...USER, recentOperations: [LOG], ...overrides }
}

function mockDetailSequence(...sequence: ManagedUserDetail[]): void {
  mock.resetHandlers()
  mock.onGet(ROLES_URL).reply(200, ok({ items: ROLES }))
  mock.onGet(USERS_URL).reply(200, ok(listData([USER], 21)))
  mock.onGet(LOGS_URL).reply(200, ok(logData([LOG], 21)))
  let index = 0
  mock.onGet(DETAIL_URL).reply(() => {
    const data = sequence[Math.min(index, sequence.length - 1)]
    index += 1
    return [200, ok(data)]
  })
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null
let pinia: ReturnType<typeof createPinia>

async function mount(): Promise<HTMLElement> {
  host = document.createElement('div')
  document.body.appendChild(host)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/admin/users', component: UsersView }],
  })
  await router.push('/admin/users')
  await router.isReady()
  app = createApp({ render: () => h(UsersView) })
  app.use(ElementPlus)
  app.use(pinia)
  app.use(router)
  app.mount(host)
  return host
}

async function until(check: () => boolean, describeState: () => string): Promise<void> {
  await vi.waitFor(
    () => {
      if (!check()) throw new Error(describeState())
    },
    { timeout: 4000, interval: 20 },
  )
}

function button(root: ParentNode, text: string): HTMLButtonElement | undefined {
  return [...root.querySelectorAll('button')].find((item) => item.textContent?.trim() === text)
}

function checkbox(root: ParentNode, text: string): HTMLInputElement | undefined {
  const label = [...root.querySelectorAll('label')].find((item) => item.textContent?.includes(text))
  return label?.querySelector('input[type="checkbox"]') ?? undefined
}

function textInputs(root: ParentNode): HTMLInputElement[] {
  return [...root.querySelectorAll('input')]
    .filter((input) => input.type === 'text')
    .map((input) => input as HTMLInputElement)
}

function activeDialog(): HTMLElement | null {
  const overlay = document.querySelector('.el-overlay-dialog:not(.is-closing)')
  const title = overlay?.querySelector('.el-dialog__title')
  return title?.textContent?.trim() ? overlay : null
}

async function waitDialog(text: string): Promise<HTMLElement> {
  await until(() => activeDialog()?.textContent?.includes(text) === true, () => document.body.textContent ?? '')
  return activeDialog() as HTMLElement
}

function passwordInputs(root: ParentNode): HTMLInputElement[] {
  return [...root.querySelectorAll('input[type="password"]')].map((input) => input as HTMLInputElement)
}

function setValue(input: HTMLInputElement, value: string): void {
  input.value = value
  input.dispatchEvent(new Event('input', { bubbles: true }))
}

async function selectOption(selectIndex: number, label: string): Promise<void> {
  const selects = document.querySelectorAll('.filter-grid .el-select')
  const input = selects[selectIndex]?.querySelector('input')
  if (!(input instanceof HTMLElement)) throw new Error('missing filter select')
  input.click()
  await nextTick()
  const option = [...document.querySelectorAll('.el-select-dropdown__item')]
    .find((item) => item.textContent?.trim() === label)
  if (!(option instanceof HTMLElement)) throw new Error(`missing option ${label}`)
  option.click()
  await nextTick()
}

async function openDetail(): Promise<HTMLElement> {
  const root = host!
  button(root, '查看详情')?.click()
  await nextTick()
  await until(() => document.querySelector('.el-drawer')?.textContent?.includes('账号操作') === true, () => document.body.textContent ?? '')
  return document.querySelector('.el-drawer') as HTMLElement
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  pinia = createPinia()
  setActivePinia(pinia)
  useUserStore().setSession({
    user: {
      id: 'admin-1',
      username: 'admin',
      displayName: '管理员',
      roles: [{ code: 'admin', name: '管理员' }],
      permissions: ['user:manage'],
      mustChangePassword: false,
      version: 1,
      homePath: '/admin/dashboard',
      status: 'ENABLED',
    },
    csrfToken: 'csrf-token',
  })
  mock.onGet(ROLES_URL).reply(200, ok({ items: ROLES }))
  mock.onGet(USERS_URL).reply(200, ok(listData([USER], 21)))
  mock.onGet(DETAIL_URL).reply(200, ok(detailData()))
  mock.onGet(LOGS_URL).reply(200, ok(logData([LOG], 21)))
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  document.body.innerHTML = ''
})

describe('admin user management', () => {
  it('filters by keyword, role and status, paginates, and exposes no delete action', async () => {
    const root = await mount()
    await until(() => root.textContent?.includes('学员一') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('员工')
    expect(root.textContent).not.toContain('删除用户')

    setValue(root.querySelector('.filter-grid input') as HTMLInputElement, '学员')
    button(root, '筛选')?.click()
    await until(() => mock.history.get.filter((request) => request.url === USERS_URL).length >= 2, () => 'missing keyword request')
    let request = mock.history.get.filter((item) => item.url === USERS_URL).at(-1)
    expect(Object.fromEntries(request?.params ?? [])).toMatchObject({ keyword: '学员', page: '1' })

    await selectOption(0, '讲师')
    await selectOption(1, '停用')
    button(root, '筛选')?.click()
    await until(() => {
      const latest = mock.history.get.filter((item) => item.url === USERS_URL).at(-1)
      const params = Object.fromEntries(latest?.params ?? [])
      return params.roleCode === 'lecturer' && params.status === 'DISABLED'
    }, () => 'missing role/status request')
    request = mock.history.get.filter((item) => item.url === USERS_URL).at(-1)
    expect(Object.fromEntries(request?.params ?? [])).toMatchObject({ page: '1', pageSize: '20' })

    const next = root.querySelector('.table-footer .btn-next')
    if (!(next instanceof HTMLElement)) throw new Error('missing next page button')
    next.click()
    await until(() => {
      const latest = mock.history.get.filter((item) => item.url === USERS_URL).at(-1)
      return Object.fromEntries(latest?.params ?? []).page === '2'
    }, () => 'missing page 2 request')
  })

  it('validates and creates a user with roles and a submit-only temporary password', async () => {
    mock.onPost(USERS_URL).reply(201, ok({ ...USER, id: 'user-2', username: 'new_user', version: 0, mustChangePassword: true }))
    const root = await mount()
    await until(() => root.textContent?.includes('学员一') === true, () => root.textContent ?? '')
    button(root, '新增用户')?.click()
    await nextTick()
    const dialog = await waitDialog('新增用户')
    button(dialog, '创建用户')?.click()
    await nextTick()
    expect(dialog.textContent).toContain('账号长度必须为 3～50 个字符')
    expect(mock.history.post).toHaveLength(0)

    const inputs = textInputs(dialog)
    setValue(inputs[0], 'new_user')
    setValue(inputs[1], '新用户')
    checkbox(dialog, '员工')?.click()
    const passwords = passwordInputs(dialog)
    setValue(passwords[0], 'Temp1234')
    setValue(passwords[1], 'Temp1234')
    await nextTick()
    button(dialog, '创建用户')?.click()
    await until(() => mock.history.post.length === 1 && !activeDialog(), () => document.body.textContent ?? '')

    expect(JSON.parse(String(mock.history.post[0]?.data))).toEqual({
      username: 'new_user',
      displayName: '新用户',
      roleCodes: ['employee'],
      temporaryPassword: 'Temp1234',
    })
    expect(mock.history.post).toHaveLength(1)
    expect(document.body.textContent).not.toContain('Temp1234')
    expect(activeDialog()).toBeNull()
  })

  it('updates the display name with the detail version and reloads the result', async () => {
    const updated = { ...USER, displayName: '新显示名称', version: 3 }
    mockDetailSequence(detailData(), detailData(updated))
    mock.onPatch(DETAIL_URL).reply(200, ok(updated))
    const root = await mount()
    await until(() => root.textContent?.includes('学员一') === true, () => root.textContent ?? '')
    const drawer = await openDetail()
    expect(drawer.textContent).toContain('个人资料自助')
    expect(drawer.textContent).toContain('课程学习')
    expect(drawer.textContent).toContain('评分与评论')
    expect(drawer.textContent).not.toContain('profile:self')
    button(drawer, '编辑显示名称')?.click()
    await nextTick()
    const dialog = await waitDialog('编辑显示名称')
    setValue(textInputs(dialog)[0], '新显示名称')
    button(dialog, '保存显示名称')?.click()
    await until(() => mock.history.patch.length === 1, () => 'missing profile update')
    expect(JSON.parse(String(mock.history.patch[0]?.data))).toEqual({ displayName: '新显示名称', version: 2 })
    await until(() => drawer.textContent?.includes('新显示名称') === true, () => drawer.textContent ?? '')
    expect(drawer.textContent).toContain('保存显示名称已生效')
  })

  it('confirms multi-role assignment and requires reconfirmation after a version conflict', async () => {
    const latest = { ...USER, displayName: '他人已更新', version: 4 }
    const updated = { ...latest, roles: [...USER.roles, { code: 'lecturer' as const, name: '讲师' }], version: 5 }
    mockDetailSequence(detailData(), detailData(latest), detailData(updated))
    mock.onPut(`${DETAIL_URL}/roles`).replyOnce(409, failure('VERSION_CONFLICT'))
    mock.onPut(`${DETAIL_URL}/roles`).reply(200, ok(updated))
    const root = await mount()
    await until(() => root.textContent?.includes('学员一') === true, () => root.textContent ?? '')
    const drawer = await openDetail()
    button(drawer, '分配角色')?.click()
    await nextTick()
    let dialog = await waitDialog('分配角色')
    checkbox(dialog, '讲师')?.click()
    await nextTick()
    button(dialog, '确认分配角色')?.click()
    await nextTick()
    expect(dialog.textContent).toContain('请确认本次高风险操作')
    expect(mock.history.put).toHaveLength(0)
    checkbox(dialog, '我确认以所选角色')?.click()
    await nextTick()
    button(dialog, '确认分配角色')?.click()
    await until(() => drawer.textContent?.includes('数据已被他人修改') === true, () => drawer.textContent ?? '')
    expect(mock.history.put).toHaveLength(1)
    expect(JSON.parse(String(mock.history.put[0]?.data))).toEqual({ roleCodes: ['employee', 'lecturer'], version: 2 })
    await until(() => !activeDialog(), () => 'conflict dialog did not close')

    button(drawer, '分配角色')?.click()
    await nextTick()
    dialog = await waitDialog('分配角色')
    expect(checkbox(dialog, '我确认以所选角色')?.checked).toBe(false)
    expect(drawer.textContent).toContain('他人已更新')
    checkbox(dialog, '讲师')?.click()
    checkbox(dialog, '我确认以所选角色')?.click()
    await nextTick()
    button(dialog, '确认分配角色')?.click()
    await until(() => mock.history.put.length === 2, () => 'missing confirmed retry by user')
    expect(JSON.parse(String(mock.history.put[1]?.data))).toEqual({ roleCodes: ['employee', 'lecturer'], version: 4 })
  })

  it('requires confirmation before disabling an account and submits reason and version', async () => {
    const disabled = { ...USER, status: 'DISABLED' as const, version: 3 }
    mockDetailSequence(detailData(), detailData(disabled))
    mock.onPatch(`${DETAIL_URL}/status`).reply(200, ok(disabled))
    const root = await mount()
    await until(() => root.textContent?.includes('学员一') === true, () => root.textContent ?? '')
    const drawer = await openDetail()
    button(drawer, '停用账号')?.click()
    await nextTick()
    const dialog = await waitDialog('变更账号状态')
    button(dialog, '确认变更状态')?.click()
    await nextTick()
    expect(dialog.textContent).toContain('请确认本次高风险操作')
    expect(mock.history.patch).toHaveLength(0)
    setValue(dialog.querySelector('textarea') as HTMLInputElement, '员工离职')
    checkbox(dialog, '我确认停用该账号')?.click()
    await nextTick()
    button(dialog, '确认变更状态')?.click()
    await until(() => mock.history.patch.length === 1, () => 'missing status update')
    expect(JSON.parse(String(mock.history.patch[0]?.data))).toEqual({ status: 'DISABLED', reason: '员工离职', version: 2 })
    await until(() => drawer.textContent?.includes('确认变更状态已生效') === true, () => drawer.textContent ?? '')
  })

  it('resets a password with a fresh idempotency key and never renders the password', async () => {
    const reset = { ...USER, mustChangePassword: true, version: 3 }
    mockDetailSequence(detailData(), detailData(reset))
    mock.onPost(`${DETAIL_URL}/password-reset`).reply(200, ok({ reset: true }))
    const root = await mount()
    await until(() => root.textContent?.includes('学员一') === true, () => root.textContent ?? '')
    const drawer = await openDetail()
    button(drawer, '重置密码')?.click()
    await nextTick()
    const dialog = await waitDialog('重置密码')
    const passwords = passwordInputs(dialog)
    setValue(passwords[0], 'Reset1234')
    setValue(passwords[1], 'Reset1234')
    button(dialog, '确认重置密码')?.click()
    await nextTick()
    expect(dialog.textContent).toContain('请确认本次高风险操作')
    expect(mock.history.post).toHaveLength(0)
    checkbox(dialog, '我确认重置该账号密码')?.click()
    await nextTick()
    button(dialog, '确认重置密码')?.click()
    await until(() => drawer.textContent?.includes('密码已重置') === true, () => drawer.textContent ?? '')

    expect(mock.history.post).toHaveLength(1)
    const request = mock.history.post[0]
    expect(JSON.parse(String(request?.data))).toEqual({ temporaryPassword: 'Reset1234' })
    expect((request?.headers as Record<string, unknown>)['Idempotency-Key']).toEqual(expect.any(String))
    expect(document.body.textContent).not.toContain('Reset1234')
    expect(drawer.textContent).toContain('新密码未在页面回显')
  })

  it('does not replay a failed password reset and clears the secret', async () => {
    mock.onPost(`${DETAIL_URL}/password-reset`).networkError()
    const root = await mount()
    await until(() => root.textContent?.includes('学员一') === true, () => root.textContent ?? '')
    const drawer = await openDetail()
    button(drawer, '重置密码')?.click()
    await nextTick()
    const dialog = await waitDialog('重置密码')
    const passwords = passwordInputs(dialog)
    setValue(passwords[0], 'Reset1234')
    setValue(passwords[1], 'Reset1234')
    checkbox(dialog, '我确认重置该账号密码')?.click()
    await nextTick()
    button(dialog, '确认重置密码')?.click()
    await until(() => drawer.textContent?.includes('操作失败，未自动重试') === true, () => drawer.textContent ?? '')
    await until(() => !activeDialog(), () => 'failed reset dialog did not close')
    expect(mock.history.post).toHaveLength(1)
    expect(document.body.textContent).not.toContain('Reset1234')
    expect(activeDialog()).toBeNull()
  })

  it('renders paginated operation logs as read-only text without XSS or delete controls', async () => {
    const root = await mount()
    await until(() => root.textContent?.includes('学员一') === true, () => root.textContent ?? '')
    const drawer = await openDetail()
    await until(() => drawer.textContent?.includes('修改资料') === true, () => drawer.textContent ?? '')
    const detail = drawer.querySelector('.log-detail')
    expect(detail?.textContent).toContain('window.attacked=1')
    expect(detail?.querySelector('img')).toBeNull()
    expect(drawer.textContent).not.toContain('删除操作记录')
    expect([...drawer.querySelectorAll('button')].some((item) => item.textContent?.includes('删除'))).toBe(false)

    const next = drawer.querySelector('.el-pagination .btn-next')
    if (!(next instanceof HTMLElement)) throw new Error('missing log next page button')
    next.click()
    await until(() => {
      const request = mock.history.get.filter((item) => item.url === LOGS_URL).at(-1)
      return Object.fromEntries(request?.params ?? []).page === '2'
    }, () => 'missing log page 2 request')
  })
})

describe('password reset retry after validation error (D-045 M15)', () => {
  it('keeps the dialog open and retries with a regenerated idempotency key', async () => {
    mock.onPost(`${DETAIL_URL}/password-reset`).replyOnce(400, {
      ...failure('VALIDATION_ERROR', 'temporary password rejected'),
      errors: [{ field: 'temporaryPassword', message: '密码强度不足' }],
    })
    mock.onPost(`${DETAIL_URL}/password-reset`).replyOnce(200, ok({ reset: true }))
    const root = await mount()
    await until(() => root.textContent?.includes('学员一') === true, () => root.textContent ?? '')
    const drawer = await openDetail()
    button(drawer, '重置密码')?.click()
    await nextTick()
    const dialog = await waitDialog('重置密码')
    const passwords = passwordInputs(dialog)
    setValue(passwords[0], 'Reset1234')
    setValue(passwords[1], 'Reset1234')
    checkbox(dialog, '我确认重置该账号密码')?.click()
    await nextTick()
    button(dialog, '确认重置密码')?.click()
    await until(
      () => drawer.textContent?.includes('操作未完成，请检查输入后重新确认。') === true,
      () => 'validation branch did not keep the dialog open',
    )
    expect(activeDialog()).not.toBeNull()

    // finally 已清空输入；重新填写后必须能用重新生成的幂等键成功提交。
    setValue(passwords[0], 'Reset1234')
    setValue(passwords[1], 'Reset1234')
    checkbox(dialog, '我确认重置该账号密码')?.click()
    await nextTick()
    button(dialog, '确认重置密码')?.click()
    await until(() => drawer.textContent?.includes('密码已重置') === true, () => 'retry failed')

    expect(mock.history.post).toHaveLength(2)
    const firstKey = (mock.history.post[0]?.headers as Record<string, unknown>)['Idempotency-Key']
    const secondKey = (mock.history.post[1]?.headers as Record<string, unknown>)['Idempotency-Key']
    expect(firstKey).toEqual(expect.any(String))
    expect(secondKey).toEqual(expect.any(String))
    expect(firstKey).not.toBe(secondKey)
  })
})
