import type { Cart, Dish, Order, OrderPreview, Restaurant, ToolTraceEntry, UserProfile } from './types'

const TOKEN_KEY = 'twiggy_genie_token'
const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token)
  } else {
    localStorage.removeItem(TOKEN_KEY)
  }
}

async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((options.headers as Record<string, string>) || {}),
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers })
  if (!res.ok) {
    let errMsg = `Request failed (${res.status})`
    try {
      const data = await res.json()
      if (typeof data.detail === 'string') errMsg = data.detail
      else if (Array.isArray(data.detail) && data.detail.length > 0) {
        errMsg = data.detail
          .map((item: { loc?: (string | number)[]; msg?: string }) => {
            const field = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : ''
            return field && item.msg ? `${field}: ${item.msg}` : item.msg || ''
          })
          .filter(Boolean)
          .join(' • ')
      } else if (data.detail?.message) errMsg = data.detail.message
      else if (data.error) errMsg = data.error
    } catch {
      // ignore
    }
    throw new Error(errMsg)
  }
  return res.json() as Promise<T>
}

export const api = {
  health: () => apiFetch<{ status: string; restaurants_seeded: number; agent_mode: string }>('/health'),

  signup: (payload: {
    email: string
    password: string
    full_name: string
    address: string
    city: string
    diet: string
    allergens: string[]
    budget: number
  }) => apiFetch<{ access_token: string; user: UserProfile }>('/api/auth/signup', {
    method: 'POST',
    body: JSON.stringify(payload),
  }),

  login: (email: string, password: string) =>
    apiFetch<{ access_token: string; user: UserProfile }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  quickEvalToken: (payload: { diet: string; allergens: string[]; city: string; budget: number }) =>
    apiFetch<{ token: string }>('/api/eval/token', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  me: () => apiFetch<UserProfile>('/api/auth/me'),

  updateProfile: (payload: Partial<UserProfile>) =>
    apiFetch<UserProfile>('/api/profile', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  listRestaurants: (params?: { city?: string; cuisine?: string; only_open?: boolean }) => {
    const q = new URLSearchParams()
    if (params?.city) q.set('city', params.city)
    if (params?.cuisine) q.set('cuisine', params.cuisine)
    if (params?.only_open) q.set('only_open', 'true')
    const suffix = q.toString() ? `?${q.toString()}` : ''
    return apiFetch<Restaurant[]>(`/api/restaurants${suffix}`)
  },

  getMenu: (
    restaurantId: string,
    params?: { query?: string; safe_only?: boolean; max_price?: number; max_spice?: number },
  ) => {
    const q = new URLSearchParams()
    if (params?.query) q.set('query', params.query)
    if (params?.safe_only !== undefined) q.set('safe_only', String(params.safe_only))
    if (params?.max_price !== undefined) q.set('max_price', String(params.max_price))
    if (params?.max_spice !== undefined) q.set('max_spice', String(params.max_spice))
    const suffix = q.toString() ? `?${q.toString()}` : ''
    return apiFetch<{ restaurant: Restaurant; dishes: Dish[] }>(`/api/restaurants/${restaurantId}/menu${suffix}`)
  },

  getCart: () => apiFetch<Cart>('/api/cart'),

  addToCart: (dish_id: string, quantity = 1) =>
    apiFetch<Cart>('/api/cart/items', {
      method: 'POST',
      body: JSON.stringify({ dish_id, quantity }),
    }),

  updateCartItem: (dish_id: string, quantity: number) =>
    apiFetch<Cart>(`/api/cart/items/${dish_id}`, {
      method: 'PUT',
      body: JSON.stringify({ quantity }),
    }),

  clearCart: () => apiFetch<Cart>('/api/cart', { method: 'DELETE' }),

  previewOrder: () => apiFetch<OrderPreview>('/api/orders/preview', { method: 'POST' }),

  placeOrder: (confirmation_id: string, high_value_confirmed: boolean) =>
    apiFetch<Order>('/api/orders', {
      method: 'POST',
      body: JSON.stringify({ confirmation_id, high_value_confirmed }),
    }),

  listOrders: () => apiFetch<Order[]>('/api/orders'),

  advanceOrder: (order_id: string) =>
    apiFetch<Order>(`/api/orders/${order_id}/advance`, { method: 'POST' }),

  cancelOrder: (order_id: string) =>
    apiFetch<Order>(`/api/orders/${order_id}/cancel`, { method: 'POST' }),
}

export interface StreamHandlers {
  onTool: (trace: ToolTraceEntry) => void
  onToken: (text: string) => void
  onDone: (payload: {
    session_id: string
    reply: string
    agent_mode: string
    tool_trace: ToolTraceEntry[]
    recommendations: { restaurants?: Restaurant[]; dishes?: any[] }
    cart: Cart | null
    preview: OrderPreview | null
    order: Order | null
  }) => void
  onError: (err: string) => void
}

export async function streamChat(
  message: string,
  sessionId: string | null,
  handlers: StreamHandlers,
): Promise<void> {
  const token = getToken()
  const res = await fetch(`${API_BASE}/api/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ message, session_id: sessionId }),
  })

  if (!res.ok || !res.body) {
    handlers.onError(`Chat stream failed (${res.status})`)
    return
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    const blocks = buffer.split('\n\n')
    buffer = blocks.pop() || ''

    for (const block of blocks) {
      const lines = block.split('\n')
      let event = 'message'
      let dataStr = ''
      for (const line of lines) {
        if (line.startsWith('event:')) event = line.slice(6).trim()
        else if (line.startsWith('data:')) dataStr += line.slice(5).trim()
      }
      if (!dataStr) continue
      try {
        const parsed = JSON.parse(dataStr)
        if (event === 'tool') handlers.onTool(parsed)
        else if (event === 'token') handlers.onToken(parsed.text || '')
        else if (event === 'done') handlers.onDone(parsed)
      } catch {
        // ignore malformed chunk
      }
    }
  }
}
