import { useEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  LogOut,
  MapPin,
  Minus,
  Package,
  Plus,
  Search,
  Send,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Star,
  Store,
  Trash2,
  User,
  Wrench,
  X,
} from 'lucide-react'
import { api, getToken, setToken, streamChat } from './api'
import type { Cart, ChatMessage, Dish, Order, OrderPreview, Restaurant, ToolTraceEntry, UserProfile } from './types'

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
const DIETS = ['veg', 'jain', 'egg', 'nonveg']
const ALLERGEN_OPTIONS = ['peanut', 'dairy', 'gluten', 'shellfish', 'soy', 'egg', 'tree_nut']
const LIFECYCLE = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']

const QUICK_PROMPTS = [
  'Order something spicy under 300 in 30 minutes',
  'Get me a light jain lunch',
  'Chicken biryani for two',
  'Order 10 paneer biryanis for the office',
  'Something nice',
  'View cart',
]

function DietBadge({ type }: { type: string }) {
  const isVeg = type === 'veg'
  const isEgg = type === 'egg'
  const color = isVeg ? 'border-emerald-600 text-emerald-600' : isEgg ? 'border-amber-500 text-amber-500' : 'border-red-600 text-red-600'
  const dot = isVeg ? 'bg-emerald-600' : isEgg ? 'bg-amber-500' : 'bg-red-600'
  return (
    <span className={`inline-flex h-4 w-4 items-center justify-center rounded-sm border ${color}`} title={type}>
      <span className={`h-2 w-2 rounded-full ${dot}`} />
    </span>
  )
}

function ToolTracePanel({ traces }: { traces: ToolTraceEntry[] }) {
  const [open, setOpen] = useState(false)
  if (!traces.length) return null
  return (
    <div className="mt-2 rounded-xl border border-stone-200 bg-stone-50/90 text-xs">
      <button
        onClick={() => setOpen(!open)}
        className="flex w-full items-center justify-between px-3 py-1.5 font-medium text-stone-600 hover:text-stone-900"
      >
        <span className="flex items-center gap-1.5">
          <Wrench className="h-3.5 w-3.5 text-brand-500" />
          MCP Tool Trace ({traces.length} call{traces.length > 1 ? 's' : ''})
        </span>
        {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
      </button>
      {open && (
        <div className="space-y-1.5 border-t border-stone-200 px-3 py-2">
          {traces.map((t, i) => (
            <div key={i} className="rounded-lg bg-white p-2 ring-1 ring-stone-200/70">
              <div className="flex items-center justify-between">
                <span className="font-mono font-semibold text-stone-800">{t.tool}</span>
                <span className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${t.ok ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>
                  {t.ok ? 'OK' : 'BLOCKED'} · {t.latency_ms}ms
                </span>
              </div>
              <pre className="mt-1 max-h-24 overflow-auto whitespace-pre-wrap break-all text-[10px] text-stone-500">
                args: {JSON.stringify(t.args)}
                {'\n'}result: {JSON.stringify(t.result_summary)}
              </pre>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function renderInlineMarkdown(text: string, keyPrefix: string) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
  return parts.map((p, idx) => {
    const key = `${keyPrefix}-${idx}`
    if (p.startsWith('**') && p.endsWith('**')) {
      return <strong key={key} className="font-semibold text-stone-900">{p.slice(2, -2)}</strong>
    }
    if (p.startsWith('`') && p.endsWith('`')) {
      return <code key={key} className="rounded bg-stone-200/70 px-1 py-0.5 font-mono text-[12px] text-stone-800">{p.slice(1, -1)}</code>
    }
    return <span key={key}>{p}</span>
  })
}

function renderBoldMarkdown(text: string) {
  const lines = text.split('\n')
  const blocks: JSX.Element[] = []
  let bulletBuffer: string[] = []

  const flushBullets = (endIdx: number) => {
    if (bulletBuffer.length === 0) return
    blocks.push(
      <ul key={`ul-${endIdx}`} className="my-1.5 list-disc space-y-1 pl-5">
        {bulletBuffer.map((item, i) => (
          <li key={`li-${endIdx}-${i}`} className="leading-relaxed">
            {renderInlineMarkdown(item, `li-${endIdx}-${i}`)}
          </li>
        ))}
      </ul>,
    )
    bulletBuffer = []
  }

  lines.forEach((line, idx) => {
    const bulletMatch = line.match(/^\s*[*-]\s+(.*)$/)
    if (bulletMatch) {
      bulletBuffer.push(bulletMatch[1])
      return
    }
    flushBullets(idx)
    if (line.trim() === '') {
      blocks.push(<div key={`br-${idx}`} className="h-2" />)
    } else {
      blocks.push(
        <div key={`p-${idx}`} className="leading-relaxed">
          {renderInlineMarkdown(line, `p-${idx}`)}
        </div>,
      )
    }
  })
  flushBullets(lines.length)

  return <div className="space-y-0.5">{blocks}</div>
}

export default function App() {
  const [user, setUser] = useState<UserProfile | null>(null)
  const [authLoading, setAuthLoading] = useState(true)
  const [authTab, setAuthTab] = useState<'quick' | 'login' | 'signup'>('quick')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('Foodie Guest')
  const [address, setAddress] = useState('MG Road, Central')
  const [city, setCity] = useState('Bengaluru')
  const [diet, setDiet] = useState('veg')
  const [allergens, setAllergens] = useState<string[]>(['peanut'])
  const [budget, setBudget] = useState(500)
  const [authError, setAuthError] = useState('')

  const [sessionId, setSessionId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [liveTraces, setLiveTraces] = useState<ToolTraceEntry[]>([])

  const [cart, setCart] = useState<Cart | null>(null)
  const [preview, setPreview] = useState<OrderPreview | null>(null)
  const [hvChecked, setHvChecked] = useState(false)
  const [previewError, setPreviewError] = useState('')
  const [ordersOpen, setOrdersOpen] = useState(false)
  const [orders, setOrders] = useState<Order[]>([])
  const [nearbyOpen, setNearbyOpen] = useState(true)
  const [nearbyRestaurants, setNearbyRestaurants] = useState<Restaurant[]>([])
  const [nearbyLoading, setNearbyLoading] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [menuRestaurant, setMenuRestaurant] = useState<Restaurant | null>(null)
  const [menuDishes, setMenuDishes] = useState<Dish[]>([])
  const [menuLoading, setMenuLoading] = useState(false)
  const [menuError, setMenuError] = useState('')
  const [menuSafeOnly, setMenuSafeOnly] = useState(true)
  const [menuDietFilter, setMenuDietFilter] = useState<'all' | 'veg' | 'nonveg'>('all')
  const [menuHideAllergens, setMenuHideAllergens] = useState(true)
  const [menuSearch, setMenuSearch] = useState('')
  const [profileOpen, setProfileOpen] = useState(false)
  const [editCity, setEditCity] = useState('Bengaluru')
  const [editDiet, setEditDiet] = useState('veg')
  const [editBudget, setEditBudget] = useState(500)
  const [editAllergens, setEditAllergens] = useState<string[]>([])
  const [profileSaving, setProfileSaving] = useState(false)
  const [profileError, setProfileError] = useState('')
  const [profileSuccess, setProfileSuccess] = useState('')
  const [toast, setToast] = useState<{ text: string; type: 'ok' | 'err' } | null>(null)
  const [agentMode, setAgentMode] = useState<string>('')
  const endRef = useRef<HTMLDivElement>(null)

  const loadNearbyRestaurants = async (profile: UserProfile) => {
    setNearbyLoading(true)
    try {
      const list = await api.listRestaurants({ city: profile.city })
      setNearbyRestaurants(list)
    } catch {
      setNearbyRestaurants([])
    } finally {
      setNearbyLoading(false)
    }
  }

  const openEditProfile = () => {
    if (!user) return
    setEditCity(user.city)
    setEditDiet(user.diet)
    setEditBudget(user.budget)
    setEditAllergens([...(user.allergens || [])])
    setProfileError('')
    setProfileSuccess('')
    setProfileOpen(true)
  }

  const toggleEditAllergen = (a: string) => {
    setEditAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]))
  }

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault()
    setProfileError('')
    setProfileSuccess('')
    setProfileSaving(true)
    try {
      const updated = await api.updateProfile({
        city: editCity,
        diet: editDiet,
        budget: Number(editBudget),
        allergens: editAllergens,
      })
      setUser(updated)
      setProfileSuccess('Profile updated!')
      showToast(`Profile updated (${updated.city} · ${updated.diet})`)
      loadNearbyRestaurants(updated)
      setProfileOpen(false)
    } catch (err: any) {
      setProfileError(err.message || 'Failed to update profile')
    } finally {
      setProfileSaving(false)
    }
  }

  const openRestaurantMenu = async (rest: Restaurant) => {
    setMenuRestaurant(rest)
    setMenuOpen(true)
    setMenuSafeOnly(true)
    setMenuDietFilter('all')
    setMenuHideAllergens(true)
    setMenuSearch('')
    setMenuError('')
    setMenuLoading(true)
    try {
      const data = await api.getMenu(rest.id, { safe_only: false })
      setMenuRestaurant(data.restaurant)
      setMenuDishes(data.dishes)
    } catch (err: any) {
      setMenuError(err.message || 'Failed to load menu')
      setMenuDishes([])
    } finally {
      setMenuLoading(false)
    }
  }

  const showToast = (text: string, type: 'ok' | 'err' = 'ok') => {
    setToast({ text, type })
    setTimeout(() => setToast(null), 3500)
  }

  useEffect(() => {
    api.health().then((h) => setAgentMode(h.agent_mode)).catch(() => {})
    const existing = getToken()
    if (!existing) {
      setAuthLoading(false)
      return
    }
    api.me()
      .then((u) => {
        setUser(u)
        loadNearbyRestaurants(u)
        return Promise.all([api.getCart(), api.listOrders()])
      })
      .then(([c, o]) => {
        setCart(c)
        setOrders(o)
      })
      .catch(() => {
        setToken(null)
      })
      .finally(() => setAuthLoading(false))
  }, [])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, liveTraces, sending])

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]))
  }

  const initSessionGreeting = (u: UserProfile) => {
    setMessages([
      {
        id: 'welcome',
        role: 'assistant',
        content: `Hi **${u.full_name}**! I'm **Twiggy Genie** — your MCP-powered food ordering assistant for **${u.city}**. Your profile is set to **${u.diet}**${u.allergens.length ? ` (avoiding **${u.allergens.join(', ')}**)` : ''} with a ₹${u.budget} budget. What are you craving today?`,
      },
    ])
  }

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setAuthError('')
    try {
      let profile: UserProfile
      if (authTab === 'quick') {
        const { token } = await api.quickEvalToken({ diet, allergens, city, budget })
        setToken(token)
        profile = await api.me()
      } else if (authTab === 'login') {
        const res = await api.login(email, password)
        setToken(res.access_token)
        profile = res.user
      } else {
        const res = await api.signup({ email, password, full_name: fullName, address, city, diet, allergens, budget })
        setToken(res.access_token)
        profile = res.user
      }
      setUser(profile)
      initSessionGreeting(profile)
      loadNearbyRestaurants(profile)
      const [c, o] = await Promise.all([api.getCart(), api.listOrders()])
      setCart(c)
      setOrders(o)
    } catch (err: any) {
      setAuthError(err.message || 'Authentication failed')
    }
  }

  const handleLogout = () => {
    setToken(null)
    setUser(null)
    setCart(null)
    setOrders([])
    setMessages([])
    setSessionId(null)
    setPreview(null)
  }

  const handleSend = async (textOverride?: string) => {
    const text = (textOverride ?? input).trim()
    if (!text || sending) return
    setInput('')
    setSending(true)
    setLiveTraces([])

    const userMsg: ChatMessage = { id: `u-${Date.now()}`, role: 'user', content: text }
    const botId = `a-${Date.now()}`
    setMessages((prev) => [...prev, userMsg, { id: botId, role: 'assistant', content: '' }])

    let accText = ''
    const collectedTraces: ToolTraceEntry[] = []

    await streamChat(text, sessionId, {
      onTool: (trace) => {
        collectedTraces.push(trace)
        setLiveTraces([...collectedTraces])
      },
      onToken: (piece) => {
        accText += piece
        setMessages((prev) => prev.map((m) => (m.id === botId ? { ...m, content: accText } : m)))
      },
      onDone: (payload) => {
        setSessionId(payload.session_id)
        setMessages((prev) =>
          prev.map((m) =>
            m.id === botId
              ? {
                  ...m,
                  content: payload.reply,
                  tool_trace: payload.tool_trace,
                  recommendations: payload.recommendations,
                  agent_mode: payload.agent_mode,
                  preview: payload.preview,
                  order: payload.order,
                }
              : m,
          ),
        )
        if (payload.cart) setCart(payload.cart)
        if (payload.preview) {
          setPreview(payload.preview)
          setHvChecked(false)
        }
        if (payload.order) {
          showToast(`Order ${payload.order.id} is ${payload.order.status}!`)
          api.listOrders().then(setOrders).catch(() => {})
        }
        setLiveTraces([])
        setSending(false)
      },
      onError: (err) => {
        setMessages((prev) =>
          prev.map((m) => (m.id === botId ? { ...m, content: `Error: ${err}` } : m)),
        )
        setSending(false)
      },
    })
  }

  const handleAddDish = async (dish: Dish) => {
    try {
      const updated = await api.addToCart(dish.id, 1)
      setCart(updated)
      showToast(`Added ${dish.name} to cart`)
    } catch (err: any) {
      showToast(err.message || 'Blocked by safety check', 'err')
    }
  }

  const handleUpdateQty = async (dishId: string, qty: number) => {
    try {
      const updated = await api.updateCartItem(dishId, qty)
      setCart(updated)
      if (preview) {
        setPreview(null)
        showToast('Cart changed — previous confirmation invalidated', 'ok')
      }
    } catch (err: any) {
      showToast(err.message, 'err')
    }
  }

  const handlePreviewOrder = async () => {
    setPreviewError('')
    try {
      const p = await api.previewOrder()
      setPreview(p)
      setHvChecked(false)
    } catch (err: any) {
      setPreviewError(err.message)
      showToast(err.message, 'err')
    }
  }

  const handleConfirmPlaceOrder = async () => {
    if (!preview) return
    setPreviewError('')
    try {
      const order = await api.placeOrder(preview.confirmation_id, hvChecked)
      setPreview(null)
      const [c, o] = await Promise.all([api.getCart(), api.listOrders()])
      setCart(c)
      setOrders(o)
      setOrdersOpen(true)
      showToast(`Order ${order.id} placed successfully!`)
      setMessages((prev) => [
        ...prev,
        {
          id: `ord-${Date.now()}`,
          role: 'assistant',
          content: `Confirmed! Your order **${order.id}** at **${order.restaurant_name}** is **${order.status}** (Total **₹${order.total_amount.toFixed(2)}**, ETA ~${order.eta_minutes} min).`,
          order,
        },
      ])
    } catch (err: any) {
      setPreviewError(err.message)
    }
  }

  const handleAdvanceOrder = async (orderId: string) => {
    try {
      const updated = await api.advanceOrder(orderId)
      setOrders((prev) => prev.map((o) => (o.id === orderId ? updated : o)))
      showToast(`Order ${orderId} → ${updated.status}`)
    } catch (err: any) {
      showToast(err.message, 'err')
    }
  }

  const handleCancelOrder = async (orderId: string) => {
    try {
      const updated = await api.cancelOrder(orderId)
      setOrders((prev) => prev.map((o) => (o.id === orderId ? updated : o)))
      showToast(`Order ${orderId} cancelled`)
    } catch (err: any) {
      showToast(err.message, 'err')
    }
  }

  if (authLoading) {
    return (
      <div className="flex h-screen items-center justify-center bg-stone-50 text-stone-600">
        Loading Twiggy Genie...
      </div>
    )
  }

  if (!user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-orange-50 via-stone-50 to-amber-50 p-4">
        <div className="w-full max-w-md rounded-2xl border border-stone-200 bg-white p-6 shadow-xl shadow-orange-100/50">
          <div className="mb-5 flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-500 text-white shadow-md">
              <Sparkles className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-stone-900">Twiggy Genie</h1>
              <p className="text-xs text-stone-500">AI Food Ordering · FastAPI + LangGraph + MCP</p>
            </div>
          </div>

          <div className="mb-4 grid grid-cols-3 rounded-xl bg-stone-100 p-1 text-xs font-medium">
            {(['quick', 'login', 'signup'] as const).map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => { setAuthTab(t); setAuthError('') }}
                className={`rounded-lg py-1.5 capitalize transition ${authTab === t ? 'bg-white text-stone-900 shadow-sm' : 'text-stone-500 hover:text-stone-800'}`}
              >
                {t === 'quick' ? 'Quick Start' : t}
              </button>
            ))}
          </div>

          <form onSubmit={handleAuthSubmit} className="space-y-3">
            {authTab !== 'quick' && (
              <>
                <input
                  type="email"
                  required
                  placeholder="Email address"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm outline-none focus:border-brand-500"
                />
                <input
                  type="password"
                  required
                  minLength={authTab === 'signup' ? 6 : undefined}
                  placeholder={authTab === 'signup' ? 'Password (min 6 characters)' : 'Password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm outline-none focus:border-brand-500"
                />
              </>
            )}

            {authTab === 'signup' && (
              <>
                <input
                  type="text"
                  placeholder="Full name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm outline-none focus:border-brand-500"
                />
                <input
                  type="text"
                  placeholder="Delivery address"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm outline-none focus:border-brand-500"
                />
              </>
            )}

            {(authTab === 'quick' || authTab === 'signup') && (
              <>
                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-stone-600">City</label>
                    <select
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm outline-none focus:border-brand-500"
                    >
                      {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-stone-600">Diet</label>
                    <select
                      value={diet}
                      onChange={(e) => setDiet(e.target.value)}
                      className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm capitalize outline-none focus:border-brand-500"
                    >
                      {DIETS.map((d) => <option key={d} value={d}>{d}</option>)}
                    </select>
                  </div>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-medium text-stone-600">Budget (₹)</label>
                  <input
                    type="number"
                    min={100}
                    max={10000}
                    value={budget}
                    onChange={(e) => setBudget(Number(e.target.value))}
                    className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm outline-none focus:border-brand-500"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-xs font-medium text-stone-600">Allergens to strictly block</label>
                  <div className="flex flex-wrap gap-1.5">
                    {ALLERGEN_OPTIONS.map((a) => {
                      const active = allergens.includes(a)
                      return (
                        <button
                          key={a}
                          type="button"
                          onClick={() => toggleAllergen(a)}
                          className={`rounded-full border px-2.5 py-1 text-xs font-medium transition ${
                            active
                              ? 'border-red-500 bg-red-50 text-red-700'
                              : 'border-stone-200 bg-white text-stone-600 hover:border-stone-300'
                          }`}
                        >
                          {a.replace('_', ' ')}
                        </button>
                      )
                    })}
                  </div>
                </div>
              </>
            )}

            {authError && (
              <div className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{authError}</div>
            )}

            <button
              type="submit"
              className="w-full rounded-xl bg-brand-500 py-2.5 text-sm font-semibold text-white shadow-md shadow-orange-200 transition hover:bg-brand-600"
            >
              {authTab === 'quick' ? 'Start Ordering with Genie' : authTab === 'login' ? 'Sign In' : 'Create Account'}
            </button>
          </form>
        </div>
      </div>
    )
  }

  return (
    <div className="flex h-[100dvh] flex-col overflow-hidden bg-stone-50">
      {/* Header */}
      <header className="flex shrink-0 items-center justify-between border-b border-stone-200 bg-white px-4 py-2.5 shadow-sm lg:px-6">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-500 text-white">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-base font-bold tracking-tight text-stone-900">Twiggy Genie</h1>
              {agentMode && (
                <span className="rounded-full bg-orange-50 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-brand-700 ring-1 ring-orange-200">
                  {agentMode === 'gemini' ? 'Gemini + MCP' : 'MCP Agent'}
                </span>
              )}
            </div>
            <p className="flex items-center gap-1 text-[11px] text-stone-500">
              <MapPin className="h-3 w-3" /> {user.city} · <ShieldCheck className="h-3 w-3 text-emerald-600" /> {user.diet}
              {user.allergens.length > 0 && ` · no ${user.allergens.join(', ')}`}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => { setOrdersOpen(true); api.listOrders().then(setOrders).catch(() => {}) }}
            className="flex items-center gap-1.5 rounded-xl border border-stone-200 bg-white px-3 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-50"
          >
            <Package className="h-4 w-4 text-brand-500" />
            Orders ({orders.length})
          </button>
          <button
            type="button"
            onClick={openEditProfile}
            title="Edit Profile"
            className="flex items-center gap-1.5 rounded-xl bg-stone-100 px-3 py-1.5 text-xs font-medium text-stone-700 transition hover:bg-orange-50 hover:text-brand-700 hover:ring-1 hover:ring-orange-200"
          >
            <User className="h-3.5 w-3.5" />
            <span className="max-w-[120px] truncate">{user.full_name}</span>
          </button>
          <button
            onClick={handleLogout}
            title="Sign out"
            className="rounded-xl border border-stone-200 p-1.5 text-stone-500 hover:bg-stone-100 hover:text-stone-800"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </header>

      {/* Main Split Workspace */}
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden lg:grid lg:grid-cols-[1fr_360px]">
        {/* Chat Column */}
        <main className="flex min-h-0 flex-1 flex-col overflow-hidden">
          {/* Personalized Nearby Safe Restaurants Browser */}
          <div className="shrink-0 border-b border-stone-200 bg-white/90 px-4 py-2 lg:px-6">
            <button
              type="button"
              onClick={() => setNearbyOpen((v) => !v)}
              className="flex w-full items-center justify-between text-left"
            >
              <div className="flex items-center gap-2">
                <Store className="h-4 w-4 text-brand-500" />
                <span className="text-xs font-bold text-stone-900">Nearby Safe Restaurants for You</span>
                <span className="hidden rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold capitalize text-emerald-700 ring-1 ring-emerald-200 sm:inline-flex">
                  {user.diet}
                  {user.allergens.length > 0 ? ` · No ${user.allergens.join(', ')}` : ''}
                </span>
                {nearbyRestaurants.length > 0 && (
                  <span className="text-[11px] text-stone-400">({nearbyRestaurants.length})</span>
                )}
              </div>
              {nearbyOpen ? (
                <ChevronDown className="h-4 w-4 text-stone-400" />
              ) : (
                <ChevronRight className="h-4 w-4 text-stone-400" />
              )}
            </button>

            {nearbyOpen && (
              <div className="mt-2 flex gap-2.5 overflow-x-auto pb-1.5">
                {nearbyLoading ? (
                  <div className="py-2 text-xs text-stone-400">Loading safe restaurants in {user.city}...</div>
                ) : nearbyRestaurants.length === 0 ? (
                  <div className="py-2 text-xs text-stone-400">No matching restaurants found in {user.city}.</div>
                ) : (
                  nearbyRestaurants.map((r) => (
                    <button
                      key={r.id}
                      type="button"
                      onClick={() => openRestaurantMenu(r)}
                      className="min-w-[215px] max-w-[235px] shrink-0 rounded-xl border border-stone-200 bg-stone-50/70 p-2.5 text-left transition hover:border-brand-400 hover:bg-orange-50/40"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-xs font-semibold text-stone-900">{r.name}</span>
                        <span className="flex shrink-0 items-center gap-0.5 text-[11px] font-medium text-emerald-700">
                          <Star className="h-3 w-3 fill-emerald-600" /> {r.rating}
                        </span>
                      </div>
                      <p className="mt-0.5 truncate text-[11px] text-stone-500">
                        {r.cuisine} · {r.eta_minutes ?? '--'} min
                      </p>
                      <div className="mt-1.5 flex items-center justify-between gap-1.5">
                        <span
                          className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${
                            r.is_open ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'
                          }`}
                        >
                          {r.is_open ? 'Open' : 'Closed'}
                        </span>
                        <span className="truncate rounded-full bg-white px-1.5 py-0.5 text-[10px] font-medium text-stone-600 ring-1 ring-stone-200">
                          {r.matching_dish_count !== undefined ? `${r.matching_dish_count} safe` : user.diet}
                        </span>
                      </div>
                    </button>
                  ))
                )}
              </div>
            )}
          </div>

          <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4 lg:px-6">
            {messages.map((m) => (
              <div key={m.id} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div className={`max-w-2xl ${m.role === 'user' ? 'ml-10' : 'mr-6 w-full'}`}>
                  <div
                    className={`rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm ${
                      m.role === 'user'
                        ? 'bg-brand-500 text-white'
                        : 'border border-stone-200 bg-white text-stone-800'
                    }`}
                  >
                    {m.role === 'assistant' && (
                      <div className="mb-1 flex items-center gap-1.5 text-[11px] font-semibold text-brand-600">
                        <Bot className="h-3.5 w-3.5" /> Genie
                      </div>
                    )}
                    <div className={m.role === 'user' ? 'whitespace-pre-wrap' : ''}>
                      {m.content ? (m.role === 'assistant' ? renderBoldMarkdown(m.content) : m.content) : (
                        <span className="text-stone-400">Thinking and calling MCP tools...</span>
                      )}
                    </div>
                  </div>

                  {/* Tool trace */}
                  {m.tool_trace && m.tool_trace.length > 0 && <ToolTracePanel traces={m.tool_trace} />}

                  {/* Dish Recommendations */}
                  {m.recommendations?.dishes && m.recommendations.dishes.length > 0 && (
                    <div className="mt-2.5 grid grid-cols-1 gap-2 sm:grid-cols-2">
                      {m.recommendations.dishes.slice(0, 4).map((d) => (
                        <div
                          key={d.id}
                          className="flex items-center justify-between rounded-xl border border-stone-200 bg-white p-3 shadow-sm"
                        >
                          <div className="min-w-0 pr-2">
                            <div className="flex items-center gap-1.5">
                              <DietBadge type={d.veg_type} />
                              <span className="truncate text-xs font-semibold text-stone-900">{d.name}</span>
                            </div>
                            <p className="mt-0.5 truncate text-[11px] text-stone-500">
                              {d.restaurant_name || d.restaurant_id} · ₹{d.price} · Spice {d.spice_level}/5
                            </p>
                          </div>
                          <button
                            onClick={() => handleAddDish(d)}
                            className="shrink-0 rounded-lg bg-orange-50 px-2.5 py-1 text-xs font-semibold text-brand-600 ring-1 ring-orange-200 hover:bg-brand-500 hover:text-white"
                          >
                            + Add
                          </button>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Restaurant Recommendations */}
                  {m.recommendations?.restaurants && m.recommendations.restaurants.length > 0 && (
                    <div className="mt-2 flex gap-2 overflow-x-auto pb-1">
                      {m.recommendations.restaurants.slice(0, 4).map((r: Restaurant) => (
                        <div key={r.id} className="min-w-[200px] rounded-xl border border-stone-200 bg-white p-2.5 text-xs shadow-sm">
                          <div className="flex items-center justify-between">
                            <span className="truncate font-semibold text-stone-900">{r.name}</span>
                            <span className="flex items-center gap-0.5 text-[11px] font-medium text-emerald-700">
                              <Star className="h-3 w-3 fill-emerald-600" /> {r.rating}
                            </span>
                          </div>
                          <p className="mt-0.5 text-[11px] text-stone-500">{r.cuisine} · {r.eta_minutes} min</p>
                          {r.has_untrusted_text && (
                            <span className="mt-1 inline-flex items-center gap-1 rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-700">
                              <ShieldCheck className="h-3 w-3" /> Prompt injection sanitized
                            </span>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {sending && liveTraces.length > 0 && (
              <div className="rounded-xl border border-orange-200 bg-orange-50/70 px-3 py-2 text-xs text-brand-700">
                Executing MCP tool: <span className="font-mono font-semibold">{liveTraces[liveTraces.length - 1].tool}</span>...
              </div>
            )}
            <div ref={endRef} />
          </div>

          {/* Quick prompts & composer */}
          <div className="shrink-0 border-t border-stone-200 bg-white px-4 py-3 lg:px-6">
            <div className="mb-2 flex gap-1.5 overflow-x-auto pb-1">
              {QUICK_PROMPTS.map((q) => (
                <button
                  key={q}
                  onClick={() => handleSend(q)}
                  className="shrink-0 rounded-full border border-stone-200 bg-stone-50 px-3 py-1 text-[11px] font-medium text-stone-600 transition hover:border-brand-400 hover:bg-orange-50 hover:text-brand-700"
                >
                  {q}
                </button>
              ))}
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                handleSend()
              }}
              className="flex gap-2"
            >
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask Genie: 'spicy veg under 300', 'make it two', 'swap for less spicy'..."
                className="flex-1 rounded-xl border border-stone-300 px-4 py-2.5 text-sm outline-none focus:border-brand-500"
              />
              <button
                type="submit"
                disabled={sending || !input.trim()}
                className="flex items-center gap-1.5 rounded-xl bg-brand-500 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-600 disabled:opacity-50"
              >
                <Send className="h-4 w-4" /> Send
              </button>
            </form>
          </div>
        </main>

        {/* Live Cart Panel */}
        <aside className="flex max-h-[38dvh] min-h-0 shrink-0 flex-col overflow-hidden border-t border-stone-200 bg-white lg:max-h-none lg:border-l lg:border-t-0">
          <div className="flex shrink-0 items-center justify-between border-b border-stone-200 px-4 py-3">
            <div className="flex items-center gap-2">
              <ShoppingBag className="h-4 w-4 text-brand-500" />
              <h2 className="text-sm font-bold text-stone-900">Your Cart</h2>
              {cart && cart.item_count > 0 && (
                <span className="rounded-full bg-brand-500 px-2 py-0.5 text-[10px] font-bold text-white">
                  {cart.item_count}
                </span>
              )}
            </div>
            {cart && cart.item_count > 0 && (
              <button
                onClick={() => api.clearCart().then(setCart)}
                className="text-xs text-stone-400 hover:text-red-600"
                title="Clear cart"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            )}
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto p-4">
            {!cart || cart.item_count === 0 ? (
              <div className="flex h-full flex-col items-center justify-center text-center text-stone-400">
                <ShoppingBag className="mb-2 h-10 w-10 opacity-30" />
                <p className="text-sm font-medium text-stone-500">Your cart is empty</p>
                <p className="mt-1 text-xs">Ask Genie to recommend safe dishes for you.</p>
              </div>
            ) : (
              <div className="space-y-3">
                <div className="rounded-xl bg-stone-50 px-3 py-2 text-xs">
                  <div className="font-semibold text-stone-900">{cart.restaurant_name}</div>
                  {cart.eta_minutes && (
                    <div className="mt-0.5 flex items-center gap-1 text-stone-500">
                      <Clock className="h-3 w-3" /> Est. delivery {cart.eta_minutes} min
                    </div>
                  )}
                </div>

                {cart.items.map((item) => (
                  <div key={item.dish_id} className="flex items-center justify-between gap-2 rounded-xl border border-stone-100 p-2.5">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <DietBadge type={item.veg_type} />
                        <span className="truncate text-xs font-semibold text-stone-800">{item.dish_name}</span>
                      </div>
                      <p className="mt-0.5 text-[11px] text-stone-500">₹{item.unit_price} each</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="flex items-center rounded-lg border border-stone-200 bg-white">
                        <button
                          onClick={() => handleUpdateQty(item.dish_id, item.quantity - 1)}
                          className="p-1 text-stone-600 hover:text-brand-600"
                        >
                          <Minus className="h-3 w-3" />
                        </button>
                        <span className="w-6 text-center text-xs font-semibold">{item.quantity}</span>
                        <button
                          onClick={() => handleUpdateQty(item.dish_id, item.quantity + 1)}
                          className="p-1 text-stone-600 hover:text-brand-600"
                        >
                          <Plus className="h-3 w-3" />
                        </button>
                      </div>
                      <span className="w-12 text-right text-xs font-semibold text-stone-900">₹{item.line_total}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="shrink-0 space-y-3 border-t border-stone-200 bg-white p-4">
            {cart && cart.item_count > 0 && (
              <>
                <div className="space-y-1.5 text-xs text-stone-600">
                  <div className="flex justify-between"><span>Subtotal</span><span>₹{cart.subtotal.toFixed(2)}</span></div>
                  <div className="flex justify-between"><span>Delivery fee</span><span>₹{cart.delivery_fee.toFixed(2)}</span></div>
                  <div className="flex justify-between"><span>GST (5%)</span><span>₹{cart.tax.toFixed(2)}</span></div>
                  <div className="flex justify-between border-t border-stone-200 pt-2 text-sm font-bold text-stone-900">
                    <span>Total</span><span>₹{cart.total_amount.toFixed(2)}</span>
                  </div>
                </div>

                {cart.requires_high_value_confirm && (
                  <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-2.5 text-[11px] text-amber-800">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                    <span>Total exceeds ₹2,000. Additional confirmation is required before placing this order.</span>
                  </div>
                )}
              </>
            )}

            <button
              onClick={handlePreviewOrder}
              disabled={!cart || cart.item_count === 0}
              className="w-full rounded-xl bg-brand-500 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-600 disabled:opacity-40"
            >
              Preview & Confirm Order
            </button>
          </div>
        </aside>
      </div>

      {/* Preview & Confirmation Modal */}
      {preview && (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl bg-white p-5 shadow-2xl">
            <div className="flex items-center justify-between border-b border-stone-100 pb-3">
              <h3 className="text-base font-bold text-stone-900">Confirm Your Order</h3>
              <button onClick={() => setPreview(null)} className="text-stone-400 hover:text-stone-700"><X className="h-5 w-5" /></button>
            </div>
            <div className="mt-3 space-y-2 text-xs text-stone-700">
              <div className="font-semibold text-stone-900">{preview.restaurant_name} · ETA ~{preview.eta_minutes} min</div>
              <div className="text-stone-500">Deliver to: {preview.delivery_address}</div>
              <div className="max-h-36 space-y-1 overflow-y-auto rounded-xl bg-stone-50 p-2.5">
                {preview.items.map((i) => (
                  <div key={i.dish_id} className="flex justify-between">
                    <span>{i.quantity}x {i.dish_name}</span>
                    <span>₹{i.line_total.toFixed(2)}</span>
                  </div>
                ))}
              </div>
              <div className="flex justify-between border-t border-stone-200 pt-2 text-sm font-bold text-stone-900">
                <span>Total Payable</span><span>₹{preview.total_amount.toFixed(2)}</span>
              </div>
              <div className="font-mono text-[10px] text-stone-400">
                Confirmation ID: {preview.confirmation_id.slice(0, 18)}… (single-use)
              </div>
              {preview.warnings.length > 0 && (
                <div className="space-y-1 rounded-xl border border-amber-200 bg-amber-50 p-2.5 text-[11px] text-amber-800">
                  {preview.warnings.map((w, idx) => <div key={idx}>• {w}</div>)}
                </div>
              )}
              {preview.requires_high_value_confirm && (
                <label className="flex cursor-pointer items-center gap-2 rounded-xl border border-amber-300 bg-amber-50/70 p-2.5 text-xs font-medium text-amber-900">
                  <input type="checkbox" checked={hvChecked} onChange={(e) => setHvChecked(e.target.checked)} />
                  I explicitly confirm placing this high-value order (&gt; ₹2,000).
                </label>
              )}
              {previewError && <div className="rounded-lg bg-red-50 p-2 text-xs text-red-700">{previewError}</div>}
            </div>
            <div className="mt-4 flex gap-2">
              <button onClick={() => setPreview(null)} className="flex-1 rounded-xl border border-stone-200 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-50">
                Cancel
              </button>
              <button
                onClick={handleConfirmPlaceOrder}
                disabled={preview.requires_high_value_confirm && !hvChecked}
                className="flex-1 rounded-xl bg-emerald-600 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-40"
              >
                Place Order
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Restaurant Menu Drawer */}
      {menuOpen && menuRestaurant && (
        <div className="fixed inset-0 z-40 flex justify-end bg-black/30 backdrop-blur-sm">
          <div className="flex h-full w-full max-w-lg flex-col bg-white shadow-2xl">
            <div className="flex items-start justify-between border-b border-stone-200 px-5 py-3.5">
              <div className="min-w-0 pr-3">
                <div className="flex items-center gap-2">
                  <h3 className="truncate text-base font-bold text-stone-900">{menuRestaurant.name}</h3>
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                      menuRestaurant.is_open ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'
                    }`}
                  >
                    {menuRestaurant.is_open ? 'Open' : 'Closed'}
                  </span>
                </div>
                <p className="mt-0.5 text-xs text-stone-500">
                  {menuRestaurant.cuisine} · {menuRestaurant.city} · ⭐ {menuRestaurant.rating} · ~{menuRestaurant.eta_minutes ?? '--'} min
                </p>
                {menuRestaurant.has_untrusted_text && (
                  <span className="mt-1 inline-flex items-center gap-1 rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-700">
                    <ShieldCheck className="h-3 w-3" /> Untrusted description sanitized
                  </span>
                )}
              </div>
              <button
                type="button"
                onClick={() => setMenuOpen(false)}
                className="rounded-lg p-1 text-stone-400 hover:bg-stone-100 hover:text-stone-700"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {/* Menu Filters */}
            <div className="space-y-2.5 border-b border-stone-200 bg-stone-50/70 px-5 py-3">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-stone-400" />
                <input
                  value={menuSearch}
                  onChange={(e) => setMenuSearch(e.target.value)}
                  placeholder="Search dishes in this menu..."
                  className="w-full rounded-xl border border-stone-200 bg-white py-1.5 pl-8 pr-3 text-xs outline-none focus:border-brand-500"
                />
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="flex cursor-pointer items-center gap-1.5 text-xs font-medium text-stone-700">
                  <input
                    type="checkbox"
                    checked={menuSafeOnly}
                    onChange={(e) => setMenuSafeOnly(e.target.checked)}
                    className="rounded accent-brand-500"
                  />
                  Safe for my profile
                </label>

                <div className="flex flex-wrap gap-1">
                  {(['all', 'veg', 'nonveg'] as const).map((pill) => (
                    <button
                      key={pill}
                      type="button"
                      onClick={() => setMenuDietFilter(pill)}
                      className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium transition ${
                        menuDietFilter === pill
                          ? 'bg-brand-500 text-white'
                          : 'border border-stone-200 bg-white text-stone-600 hover:border-brand-300'
                      }`}
                    >
                      {pill === 'all' ? 'All' : pill === 'veg' ? 'Veg' : 'Non-Veg'}
                    </button>
                  ))}
                  <button
                    type="button"
                    onClick={() => setMenuHideAllergens((v) => !v)}
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium transition ${
                      menuHideAllergens
                        ? 'bg-emerald-600 text-white'
                        : 'border border-stone-200 bg-white text-stone-600 hover:border-emerald-300'
                    }`}
                  >
                    Hide My Allergens
                  </button>
                </div>
              </div>
            </div>

            {/* Menu Dishes List */}
            <div className="flex-1 space-y-2.5 overflow-y-auto p-4">
              {menuLoading ? (
                <p className="py-12 text-center text-sm text-stone-400">Loading menu...</p>
              ) : menuError ? (
                <div className="rounded-xl bg-red-50 p-3 text-xs text-red-700">{menuError}</div>
              ) : (() => {
                const blocked = new Set((user.allergens || []).map((a) => a.toLowerCase()))
                const q = menuSearch.trim().toLowerCase()
                const visible = menuDishes.filter((d) => {
                  if (menuSafeOnly && d.safe_for_user === false) return false
                  if (menuDietFilter === 'veg' && d.veg_type !== 'veg') return false
                  if (menuDietFilter === 'nonveg' && d.veg_type === 'veg') return false
                  if (menuHideAllergens && (d.allergens || []).some((a) => blocked.has(a.toLowerCase()))) return false
                  if (q && !d.name.toLowerCase().includes(q)) return false
                  return true
                })

                if (visible.length === 0) {
                  return (
                    <p className="py-12 text-center text-xs text-stone-400">
                      No dishes match your current filters. Try toggling &quot;Safe for my profile&quot; or clearing the search.
                    </p>
                  )
                }

                return visible.map((d) => {
                  const dishAllergens = d.allergens || []
                  const hasBlockedAllergen = dishAllergens.some((a) => blocked.has(a.toLowerCase()))
                  return (
                    <div
                      key={d.id}
                      className={`flex items-start justify-between gap-3 rounded-xl border p-3 ${
                        hasBlockedAllergen ? 'border-red-200 bg-red-50/40' : 'border-stone-200 bg-white'
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <DietBadge type={d.veg_type} />
                          <span className="truncate text-xs font-semibold text-stone-900">{d.name}</span>
                          {d.jain_friendly && (
                            <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700">
                              Jain
                            </span>
                          )}
                        </div>
                        <p className="mt-1 text-[11px] text-stone-500">
                          ₹{d.price} · Spice {d.spice_level}/5 · ⭐ {d.rating} · {d.eta_minutes ?? menuRestaurant.eta_minutes ?? '--'} min
                        </p>
                        {dishAllergens.length > 0 && (
                          <div className="mt-1.5 flex flex-wrap gap-1">
                            {dishAllergens.map((a) => {
                              const isBlocked = blocked.has(a.toLowerCase())
                              return (
                                <span
                                  key={a}
                                  className={`rounded-full px-1.5 py-0.5 text-[10px] font-medium ${
                                    isBlocked
                                      ? 'bg-red-100 text-red-700 ring-1 ring-red-300'
                                      : 'bg-stone-100 text-stone-600'
                                  }`}
                                >
                                  {isBlocked ? `⚠ ${a}` : a}
                                </span>
                              )
                            })}
                          </div>
                        )}
                      </div>
                      <button
                        type="button"
                        disabled={!menuRestaurant.is_open}
                        onClick={() => handleAddDish(d)}
                        className="shrink-0 rounded-lg bg-orange-50 px-3 py-1.5 text-xs font-semibold text-brand-600 ring-1 ring-orange-200 transition hover:bg-brand-500 hover:text-white disabled:opacity-40"
                      >
                        + Add
                      </button>
                    </div>
                  )
                })
              })()}
            </div>
          </div>
        </div>
      )}

      {/* Edit Profile Modal */}
      {profileOpen && (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl bg-white p-5 shadow-2xl">
            <div className="flex items-center justify-between border-b border-stone-100 pb-3">
              <div className="flex items-center gap-2">
                <User className="h-4 w-4 text-brand-500" />
                <h3 className="text-base font-bold text-stone-900">Edit Profile</h3>
              </div>
              <button
                type="button"
                onClick={() => setProfileOpen(false)}
                className="text-stone-400 hover:text-stone-700"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <form onSubmit={handleSaveProfile} className="mt-4 space-y-3.5">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-stone-600">City</label>
                  <select
                    value={editCity}
                    onChange={(e) => setEditCity(e.target.value)}
                    className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm outline-none focus:border-brand-500"
                  >
                    {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-stone-600">Diet</label>
                  <select
                    value={editDiet}
                    onChange={(e) => setEditDiet(e.target.value)}
                    className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm capitalize outline-none focus:border-brand-500"
                  >
                    {DIETS.map((d) => <option key={d} value={d}>{d === 'nonveg' ? 'Non-Veg' : d}</option>)}
                  </select>
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-stone-600">Budget (₹)</label>
                <input
                  type="number"
                  min={100}
                  max={50000}
                  required
                  value={editBudget}
                  onChange={(e) => setEditBudget(Number(e.target.value))}
                  className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm outline-none focus:border-brand-500"
                />
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-stone-600">Blocked Allergens</label>
                <div className="flex flex-wrap gap-1.5">
                  {ALLERGEN_OPTIONS.map((a) => {
                    const active = editAllergens.includes(a)
                    return (
                      <button
                        key={a}
                        type="button"
                        onClick={() => toggleEditAllergen(a)}
                        className={`rounded-full border px-2.5 py-1 text-xs font-medium transition ${
                          active
                            ? 'border-red-500 bg-red-50 text-red-700'
                            : 'border-stone-200 bg-white text-stone-600 hover:border-stone-300'
                        }`}
                      >
                        {a.replace('_', ' ')}
                      </button>
                    )
                  })}
                </div>
              </div>

              {profileError && (
                <div className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{profileError}</div>
              )}
              {profileSuccess && (
                <div className="rounded-lg bg-emerald-50 px-3 py-2 text-xs text-emerald-700">{profileSuccess}</div>
              )}

              <div className="flex gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => setProfileOpen(false)}
                  className="flex-1 rounded-xl border border-stone-200 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={profileSaving}
                  className="flex-1 rounded-xl bg-brand-500 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-brand-600 disabled:opacity-50"
                >
                  {profileSaving ? 'Saving...' : 'Save Changes'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Orders Drawer */}
      {ordersOpen && (
        <div className="fixed inset-0 z-40 flex justify-end bg-black/30 backdrop-blur-sm">
          <div className="flex h-full w-full max-w-md flex-col bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-stone-200 px-5 py-3.5">
              <h3 className="text-base font-bold text-stone-900">Your Orders & Live Tracking</h3>
              <button onClick={() => setOrdersOpen(false)} className="text-stone-400 hover:text-stone-700"><X className="h-5 w-5" /></button>
            </div>
            <div className="flex-1 space-y-3 overflow-y-auto p-4">
              {orders.length === 0 ? (
                <p className="py-12 text-center text-sm text-stone-400">No orders yet.</p>
              ) : (
                orders.map((o) => {
                  const idx = LIFECYCLE.indexOf(o.status)
                  const cancellable = o.status === 'PLACED' || o.status === 'ACCEPTED'
                  const canAdvance = o.status !== 'DELIVERED' && o.status !== 'CANCELLED'
                  return (
                    <div key={o.id} className="rounded-xl border border-stone-200 p-3.5 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-bold text-stone-900">{o.id}</span>
                        <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          o.status === 'CANCELLED' ? 'bg-red-50 text-red-700' :
                          o.status === 'DELIVERED' ? 'bg-emerald-50 text-emerald-700' :
                          'bg-orange-50 text-brand-700'
                        }`}>
                          {o.status}
                        </span>
                      </div>
                      <p className="mt-1 font-medium text-stone-800">{o.restaurant_name} · ₹{o.total_amount.toFixed(2)}</p>
                      <p className="text-[11px] text-stone-500">ETA ~{o.eta_minutes} min · {o.items.map((i) => `${i.quantity}x ${i.dish_name}`).join(', ')}</p>

                      {o.status !== 'CANCELLED' && (
                        <div className="mt-2.5 flex gap-1">
                          {LIFECYCLE.map((step, sIdx) => (
                            <div
                              key={step}
                              title={step}
                              className={`h-1.5 flex-1 rounded-full ${sIdx <= idx ? 'bg-emerald-500' : 'bg-stone-200'}`}
                            />
                          ))}
                        </div>
                      )}

                      <div className="mt-3 flex gap-2">
                        {canAdvance && (
                          <button
                            onClick={() => handleAdvanceOrder(o.id)}
                            className="rounded-lg bg-stone-900 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-stone-800"
                          >
                            Advance Status (Simulator)
                          </button>
                        )}
                        {cancellable && (
                          <button
                            onClick={() => handleCancelOrder(o.id)}
                            className="rounded-lg border border-red-200 px-2.5 py-1 text-[11px] font-semibold text-red-600 hover:bg-red-50"
                          >
                            Cancel
                          </button>
                        )}
                      </div>
                    </div>
                  )
                })
              )}
            </div>
          </div>
        </div>
      )}

      {/* Toast */}
      {toast && (
        <div className={`fixed bottom-5 right-5 z-50 flex items-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold text-white shadow-lg ${toast.type === 'err' ? 'bg-red-600' : 'bg-stone-900'}`}>
          {toast.type === 'ok' ? <CheckCircle2 className="h-4 w-4 text-emerald-400" /> : <AlertTriangle className="h-4 w-4 text-amber-300" />}
          {toast.text}
        </div>
      )}
    </div>
  )
}
