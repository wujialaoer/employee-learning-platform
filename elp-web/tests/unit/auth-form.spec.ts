import { AxiosError, type AxiosResponse } from 'axios'
import { describe, expect, it } from 'vitest'

import {
  PASSWORD_MAX_LENGTH,
  PASSWORD_MIN_LENGTH,
  USERNAME_MAX_LENGTH,
  USERNAME_MIN_LENGTH,
  describeAuthError,
  fieldLabel,
  firstFieldError,
  isCsrfFailure,
  isSessionLost,
  validateLoginInput,
  validatePasswordChangeInput,
} from '@/api/auth/auth'
import { ApiError } from '@/api/client'

function api(code: string, message = code, errors?: Array<{ field?: string; message: string }>): ApiError {
  return new ApiError(message, code, 'req_test', errors)
}

describe('validateLoginInput', () => {
  it('accepts a plausible credential pair', () => {
    expect(validateLoginInput({ username: 'employee', password: 'Passw0rd!' })).toEqual({})
    expect(validateLoginInput({ username: '  multi_role  ', password: 'x' })).toEqual({})
  })

  it('requires both fields and enforces the username length window', () => {
    expect(validateLoginInput({ username: '', password: '' })).toEqual({
      username: expect.stringContaining('账号'),
      password: expect.stringContaining('密码'),
    })
    const tooShort = 'a'.repeat(USERNAME_MIN_LENGTH - 1)
    const tooLong = 'a'.repeat(USERNAME_MAX_LENGTH + 1)
    expect(firstFieldError(validateLoginInput({ username: tooShort, password: 'x' }))).toBe('username')
    expect(firstFieldError(validateLoginInput({ username: tooLong, password: 'x' }))).toBe('username')
    expect(validateLoginInput({ username: 'a'.repeat(USERNAME_MIN_LENGTH), password: 'x' })).toEqual({})
    expect(validateLoginInput({ username: 'a'.repeat(USERNAME_MAX_LENGTH), password: 'x' })).toEqual({})
  })

  it('reports the username field first so the page can move focus', () => {
    const errors = validateLoginInput({ username: '', password: '' })
    expect(Object.keys(errors)[0]).toBe('username')
    expect(fieldLabel('username')).toBe('账号')
  })
})

describe('validatePasswordChangeInput', () => {
  const valid = { currentPassword: 'OldPass123', newPassword: 'NewPass123', confirmPassword: 'NewPass123' }

  it('accepts a policy conforming pair', () => {
    expect(validatePasswordChangeInput(valid)).toEqual({})
  })

  it('enforces the same policy as the backend password policy', () => {
    expect(validatePasswordChangeInput({ ...valid, newPassword: 'a'.repeat(PASSWORD_MIN_LENGTH - 1) })).toEqual({
      newPassword: expect.stringContaining('长度'),
      confirmPassword: expect.stringContaining('不一致'),
    })
    expect(
      firstFieldError(validatePasswordChangeInput({ ...valid, newPassword: 'a'.repeat(PASSWORD_MAX_LENGTH + 1) })),
    ).toBe('newPassword')
    expect(firstFieldError(validatePasswordChangeInput({ ...valid, newPassword: 'abcdefgh' }))).toBe('newPassword')
    expect(firstFieldError(validatePasswordChangeInput({ ...valid, newPassword: '12345678' }))).toBe('newPassword')
    expect(firstFieldError(validatePasswordChangeInput({ ...valid, newPassword: 'Ab1' }))).toBe('newPassword')
    expect(validatePasswordChangeInput({ ...valid, newPassword: 'abcdefg1', confirmPassword: 'abcdefg1' })).toEqual({})
  })

  it('uses Unicode letter and decimal-digit classes like the backend policy', () => {
    expect(
      validatePasswordChangeInput({
        ...valid,
        newPassword: '新密码１２３４５',
        confirmPassword: '新密码１２３４５',
      }),
    ).toEqual({})
    expect(
      firstFieldError(
        validatePasswordChangeInput({
          ...valid,
          newPassword: '密码abcdef',
          confirmPassword: '密码abcdef',
        }),
      ),
    ).toBe('newPassword')
    expect(
      firstFieldError(
        validatePasswordChangeInput({
          ...valid,
          newPassword: '密码½Ⅻ½½½½',
          confirmPassword: '密码½Ⅻ½½½½',
        }),
      ),
    ).toBe('newPassword')
  })

  it('requires the current password and identical confirmation', () => {
    expect(validatePasswordChangeInput({ ...valid, currentPassword: '' })).toEqual({
      currentPassword: expect.stringContaining('当前密码'),
    })
    expect(validatePasswordChangeInput({ ...valid, confirmPassword: '' })).toEqual({
      confirmPassword: expect.stringContaining('再次输入'),
    })
    expect(validatePasswordChangeInput({ ...valid, confirmPassword: 'NewPass124' })).toEqual({
      confirmPassword: expect.stringContaining('不一致'),
    })
    expect(fieldLabel('confirmPassword')).toBe('确认新密码')
  })
})

describe('describeAuthError', () => {
  it('maps the CSRF branch and keeps the message free of token material', () => {
    const missing = describeAuthError(api('CSRF_TOKEN_MISSING', 'X-CSRF-Token is required'))
    const invalid = describeAuthError(api('CSRF_TOKEN_INVALID', 'CSRF token is invalid or expired'))

    expect(missing.code).toBe('CSRF_TOKEN_MISSING')
    expect(invalid.code).toBe('CSRF_TOKEN_INVALID')
    expect(missing.message).toContain('安全校验令牌')
    expect(invalid.message).toContain('再次提交')
    expect(missing.message).not.toContain('X-CSRF-Token')
    expect(isCsrfFailure(api('CSRF_TOKEN_MISSING'))).toBe(true)
    expect(isCsrfFailure(api('CSRF_TOKEN_INVALID'))).toBe(true)
    expect(isCsrfFailure(api('INVALID_CREDENTIALS'))).toBe(false)
  })

  it('maps the documented login and change password failure codes', () => {
    const cases: Array<[string, string]> = [
      ['INVALID_CREDENTIALS', '账号或密码错误'],
      ['ACCOUNT_DISABLED', '已停用'],
      ['UNAUTHENTICATED', '重新登录'],
      ['FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED', '修改初始密码'],
      ['RATE_LIMITED', '过于频繁'],
      ['VERSION_CONFLICT', '数据已被他人修改'],
      ['SERVICE_UNAVAILABLE', '稍后重试'],
      ['INTERNAL_ERROR', '稍后重试'],
    ]
    for (const [code, fragment] of cases) {
      const display = describeAuthError(api(code))
      expect(display.code, code).toBe(code)
      expect(display.message, code).toContain(fragment)
    }
    expect(describeAuthError(api('INVALID_CREDENTIALS')).field).toBe('username')
    expect(isSessionLost(api('UNAUTHENTICATED'))).toBe(true)
    expect(isSessionLost(api('ACCOUNT_DISABLED'))).toBe(true)
    expect(isSessionLost(api('CSRF_TOKEN_INVALID'))).toBe(false)
  })

  it('translates field level validation errors', () => {
    expect(
      describeAuthError(api('VALIDATION_ERROR', 'Current password is incorrect', [{ field: 'currentPassword', message: 'Current password is incorrect' }])),
    ).toEqual({
      code: 'VALIDATION_ERROR',
      field: 'currentPassword',
      message: expect.stringContaining('当前密码不正确'),
    })
    expect(
      describeAuthError(api('VALIDATION_ERROR', 'Request Entity Too Large', [{ field: 'newPassword', message: 'Password must be between 8 and 64 characters' }])).message,
    ).toContain('密码策略')
    expect(
      describeAuthError(api('VALIDATION_ERROR', 'Validation failed', [{ field: 'password', message: 'Password is required' }])),
    ).toEqual({
      code: 'VALIDATION_ERROR',
      field: 'password',
      message: expect.stringContaining('密码填写不正确'),
    })
    expect(describeAuthError(api('VALIDATION_ERROR'))).toEqual({
      code: 'VALIDATION_ERROR',
      field: undefined,
      message: expect.stringContaining('校验失败'),
    })
  })

  it('maps unknown business codes without leaking the backend message', () => {
    const display = describeAuthError(api('SOMETHING_NEW', 'SELECT * FROM users WHERE id=1 failed'))
    expect(display.code).toBe('SOMETHING_NEW')
    expect(display.message).toBe('操作未能完成，请稍后重试。')
    expect(display.message).not.toContain('SELECT')
  })

  it('maps transport failures', () => {
    const timeout = new AxiosError('timeout of 15000ms exceeded', 'ECONNABORTED')
    const offline = new AxiosError('Network Error', 'ERR_NETWORK')
    const serverError = {
      status: 500,
      statusText: 'Internal Server Error',
      headers: {},
      config: {},
      data: { code: 'INTERNAL_ERROR', stack: 'Traceback' },
    } as unknown as AxiosResponse
    const http500 = new AxiosError('Request failed', 'ERR_BAD_RESPONSE', undefined, undefined, serverError)

    expect(describeAuthError(timeout)).toEqual({ code: 'NETWORK_TIMEOUT', message: expect.stringContaining('超时') })
    expect(describeAuthError(offline)).toEqual({ code: 'NETWORK_ERROR', message: expect.stringContaining('网络') })
    expect(describeAuthError(http500).code).toBe('HTTP_500')
    expect(describeAuthError(http500).message).toBe('操作未能完成，请稍后重试。')
    expect(describeAuthError(new Error('boom'))).toEqual({
      code: 'UNKNOWN',
      message: '操作未能完成，请稍后重试。',
    })
    expect(describeAuthError(undefined).code).toBe('UNKNOWN')
  })
})
