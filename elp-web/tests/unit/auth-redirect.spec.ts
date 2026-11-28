import { describe, expect, it } from 'vitest'

import {
  AUTH_ONLY_PATHS,
  CHANGE_PASSWORD_PATH,
  DEFAULT_HOME_PATH,
  LOGIN_PATH,
  changePasswordLocation,
  isSafeInternalPath,
  loginLocation,
  pathWithoutQuery,
  resolveRedirectTarget,
} from '@/api/auth/redirect'

const HOME = '/lecturer/dashboard'

describe('isSafeInternalPath', () => {
  it('accepts station-internal absolute paths', () => {
    const accepted = [
      '/',
      '/login',
      '/change-password',
      '/employee/dashboard',
      '/courses',
      '/courses/3f2a9c1e-5b7d-4e8a-9c2f-1d6b8a4e7f01/learn',
      '/courses?page=2&keyword=安全',
      '/my-learning#section-1',
      '/redirect?target=/courses',
      '/%E8%AF%BE%E7%A8%8B',
    ]
    for (const value of accepted) {
      expect(isSafeInternalPath(value), value).toBe(true)
    }
  })

  it('rejects empty, non-string and relative values', () => {
    expect(isSafeInternalPath('')).toBe(false)
    expect(isSafeInternalPath('   ')).toBe(false)
    expect(isSafeInternalPath(undefined)).toBe(false)
    expect(isSafeInternalPath(null)).toBe(false)
    expect(isSafeInternalPath(0)).toBe(false)
    expect(isSafeInternalPath(['//evil.example'])).toBe(false)
    expect(isSafeInternalPath({ path: '/courses' })).toBe(false)
    expect(isSafeInternalPath('courses')).toBe(false)
    expect(isSafeInternalPath('./courses')).toBe(false)
    expect(isSafeInternalPath('../courses')).toBe(false)
  })

  it('rejects protocol-relative and absolute external addresses', () => {
    const rejected = [
      '//evil.example',
      '//evil.example/path',
      '/\\evil.example',
      'https://evil.example',
      'http://evil.example',
      'HTTPS://evil.example',
      'ftp://evil.example',
      '/redirect?url=https://evil.example',
      '/redirect?url=//evil.example',
    ]
    for (const value of rejected) {
      expect(isSafeInternalPath(value), value).toBe(false)
    }
  })

  it('rejects pseudo protocols and encoded bypass attempts', () => {
    const rejected = [
      'javascript:alert(1)',
      '/x?script=javascript:alert(1)',
      '/%6a%61vascript:alert(1)',
      '/\\%2f%2fevil.example',
      '/%2f%2fevil.example/../',
      '/..%2f..%2fetc/passwd',
      'data:text/html;base64,PHNjcmlwdD4=',
      '/x?payload=<script>alert(1)</script>',
      '/x?payload=%3Cscript%3E',
      '/path%20with%20space',
      '/x\n//evil.example',
      '/x%0a//evil.example',
      '/a\\b',
      '/redirect?url=https://evil.example',
    ]
    for (const value of rejected) {
      expect(isSafeInternalPath(value), value).toBe(false)
    }
  })

  it('rejects malformed percent encoding', () => {
    expect(isSafeInternalPath('/%zz')).toBe(false)
    expect(isSafeInternalPath('/%2')).toBe(false)
    expect(isSafeInternalPath('/%e8%af')).toBe(false)
    expect(isSafeInternalPath('/%')).toBe(false)
  })

  it('rejects oversized values', () => {
    expect(isSafeInternalPath(`/${'a'.repeat(2_048)}`)).toBe(false)
  })
})

describe('resolveRedirectTarget', () => {
  it('keeps a safe station-internal target', () => {
    expect(resolveRedirectTarget('/courses/1/learn', HOME)).toBe('/courses/1/learn')
    expect(resolveRedirectTarget('/courses?page=2', HOME)).toBe('/courses?page=2')
    expect(resolveRedirectTarget('  /my-learning  ', HOME)).toBe('/my-learning')
  })

  it('reads the first value of an array query parameter', () => {
    expect(resolveRedirectTarget(['/my-learning', '/courses'], HOME)).toBe('/my-learning')
  })

  it('falls back to the server home path for unsafe targets', () => {
    const unsafe = [
      undefined,
      null,
      '',
      '   ',
      '//evil.example',
      'https://evil.example',
      'javascript:alert(1)',
      ['/\\evil.example'],
      { nested: '/courses' },
      '/x%0a//evil.example',
    ]
    for (const value of unsafe) {
      expect(resolveRedirectTarget(value, HOME), String(value)).toBe(HOME)
    }
  })

  it('never keeps the caller on the login or change-password page', () => {
    expect(resolveRedirectTarget(LOGIN_PATH, HOME)).toBe(HOME)
    expect(resolveRedirectTarget(`${LOGIN_PATH}?redirect=/courses`, HOME)).toBe(HOME)
    expect(resolveRedirectTarget(`${CHANGE_PASSWORD_PATH}/`, HOME)).toBe(HOME)
    expect(AUTH_ONLY_PATHS).toEqual([LOGIN_PATH, CHANGE_PASSWORD_PATH])
  })

  it('falls back to the default home path when the server home path is unusable', () => {
    expect(resolveRedirectTarget('//evil.example', '//evil.example')).toBe(DEFAULT_HOME_PATH)
    expect(resolveRedirectTarget('//evil.example', '')).toBe(DEFAULT_HOME_PATH)
    expect(resolveRedirectTarget('https://evil.example', 'https://evil.example')).toBe(DEFAULT_HOME_PATH)
    expect(resolveRedirectTarget(undefined, '/403')).toBe('/403')
  })

  it('honours a custom blocked list', () => {
    expect(resolveRedirectTarget('/admin/courses', HOME, ['/admin/courses'])).toBe(HOME)
    expect(resolveRedirectTarget('/admin/courses?page=2', HOME, ['/admin/courses'])).toBe(HOME)
    expect(resolveRedirectTarget('/admin/courses', HOME, [])).toBe('/admin/courses')
  })
})

describe('auth redirect locations', () => {
  it('carries the original internal target into the auth page location', () => {
    expect(changePasswordLocation('/courses/1/learn')).toEqual({
      path: '/change-password',
      query: { redirect: '/courses/1/learn' },
    })
    expect(loginLocation('/my-learning')).toEqual({
      path: '/login',
      query: { redirect: '/my-learning' },
    })
  })

  it('never forwards an external target', () => {
    expect(changePasswordLocation('https://evil.example').query.redirect).toBe(DEFAULT_HOME_PATH)
    expect(loginLocation('//evil.example').query.redirect).toBe(DEFAULT_HOME_PATH)
    expect(loginLocation('javascript:alert(1)').query.redirect).toBe(DEFAULT_HOME_PATH)
  })

  it('separates the path from query and hash', () => {
    expect(pathWithoutQuery('/courses?page=2#top')).toBe('/courses')
    expect(pathWithoutQuery('/courses#top')).toBe('/courses')
    expect(pathWithoutQuery('/courses')).toBe('/courses')
  })
})
