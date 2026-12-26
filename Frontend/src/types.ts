export interface UserProfile {
  id: number
  email: string
  full_name: string
  address: string
  city: string
  diet: string
  allergens: string[]
  budget: number
  is_eval?: boolean
}

export interface Restaurant {
  id: string
  name: string
  city: string
  cuisine: string
  description: string
  has_untrusted_text?: boolean
  rating: number
  open_hours: string
  is_open: boolean
  price_band: number
  distance_km?: number
  eta_minutes?: number
  matching_dish_count?: number
}

export interface Dish {
  id: string
  restaurant_id: string
  restaurant_name?: string
  name: string
  veg_type: 'veg' | 'egg' | 'nonveg' | string
  jain_friendly: boolean
  spice_level: number
  allergens: string[]
  price: number
  prep_minutes: number
  rating: number
  safe_for_user?: boolean
  safety_reasons?: string[]
  eta_minutes?: number
}

export interface CartItem {
  dish_id: string
  dish_name: string
  restaurant_id: string
  veg_type: string
  jain_friendly: boolean
  spice_level: number
  allergens: string[]
  unit_price: number
  quantity: number
  line_total: number
  prep_minutes: number
}

export interface Cart {
  restaurant_id: string | null
  restaurant_name: string | null
  restaurant_is_open: boolean | null
  items: CartItem[]
  item_count: number
  subtotal: number
  delivery_fee: number
  tax: number
  total_amount: number
  eta_minutes: number | null
  cart_version: number
  requires_high_value_confirm: boolean
}

export interface OrderPreview {
  confirmation_id: string
  expires_at: string
  cart_version: number
  restaurant_id: string
  restaurant_name: string
  delivery_address: string
  items: CartItem[]
  subtotal: number
  delivery_fee: number
  tax: number
  total_amount: number
  eta_minutes: number
  requires_high_value_confirm: boolean
  high_value_threshold: number
  warnings: string[]
}

export interface OrderStatusHistory {
  status: string
  note: string
  created_at: string
}

export interface OrderItem {
  dish_id: string
  dish_name: string
  unit_price: number
  quantity: number
  line_total: number
}

export interface Order {
  id: string
  restaurant_id: string
  restaurant_name: string
  status: string
  delivery_address: string
  subtotal: number
  delivery_fee: number
  tax: number
  total_amount: number
  eta_minutes: number
  created_at: string
  items: OrderItem[]
  history: OrderStatusHistory[]
}

export interface ToolTraceEntry {
  tool: string
  args: Record<string, unknown>
  result_summary: unknown
  ok: boolean
  latency_ms: number
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  tool_trace?: ToolTraceEntry[]
  recommendations?: {
    restaurants?: Restaurant[]
    dishes?: Dish[]
  }
  agent_mode?: string
  preview?: OrderPreview | null
  order?: Order | null
}
