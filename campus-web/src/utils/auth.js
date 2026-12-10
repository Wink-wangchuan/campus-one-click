const TOKEN_KEY = 'campus_token'
const USER_KEY = 'campus_user'
const REMEMBER_KEY = 'campus_remember_username'

export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token || '')
}

export function getUser() {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || 'null')
  } catch {
    return null
  }
}

export function setUser(user) {
  localStorage.setItem(USER_KEY, JSON.stringify(user || null))
}

export function clearAuth() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}

export function getRememberedAccount() {
  return localStorage.getItem(REMEMBER_KEY) || ''
}

export function setRememberedAccount(username) {
  localStorage.setItem(REMEMBER_KEY, username || '')
}

export function clearRememberedAccount() {
  localStorage.removeItem(REMEMBER_KEY)
}
