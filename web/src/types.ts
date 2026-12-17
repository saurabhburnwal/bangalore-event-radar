export type ViewTab = 'discover' | 'database' | 'saved' | 'status'
export type EventStatus = 'ongoing' | 'upcoming' | 'past'
export type EventMode = 'offline' | 'hybrid' | 'online' | string

/** "food", "drinks", "both", or "" when the listing says neither. */
export type FoodDrink = 'food' | 'drinks' | 'both' | ''

export interface EventItem {
  id: string
  title: string
  url: string
  source: string
  sources?: string[]
  start: string | null
  end: string | null
  reg_deadline: string | null
  mode: EventMode
  city: string
  venue: string
  where: string
  area?: string
  host: string
  org: string
  kind: string
  category: string
  tier: string
  score: number
  reasons: string[]
  topics: string[]
  prize_inr: number
  ppi: boolean
  perks: string
  fee?: string
  /** What the listing says it provides. Absent on catalogs built before this existed. */
  food_drink?: FoodDrink
  team_min: number | null
  team_max: number | null
  rounds: string
  summary?: string
  office: boolean
  sold_out: boolean
  filling: boolean
  first_seen: string
  archived?: boolean
}

export interface CatalogStats {
  active_events?: number
  total_events?: number
  hackathons?: number
  office_visits?: number
  total_prize_inr?: number
  avg_prize_inr?: number
  organizers?: number
}

export interface GigLead {
  title: string
  url: string
  pay: string
  first_seen: string
}

export interface CatalogData {
  version?: number
  usd_inr?: number
  closing_soon_hours?: number
  last_usable?: string | null
  areas?: string[]
  stats?: CatalogStats
  events: EventItem[]
  gigs?: GigLead[]
  annual_programs?: Array<{ name: string; opens: string; url: string; note?: string }>
}

export interface SourceStatusRow {
  outcome?: string
  events?: number
  last_usable?: string | null
}

export interface StatusData {
  started_at: string
  last_attempt?: string
  last_usable?: string | null
  polls: string[]
  sources: Record<string, SourceStatusRow>
}

export interface DiscoverFilters {
  q: string
  mode: string
  type: string
  topic: string
  source: string
  team: string
  area: string
  /** '' | 'soon' (closing within the closing-soon window) | 'week' (closing within 7 days) */
  deadline: string
  /** '' | 'week' | 'month': event starts (or is running) within that window */
  when: string
}

export type Timeframe = 'active' | 'week' | 'ongoing' | 'past' | 'all'
export type SortField = 'date' | 'deadline' | 'prize' | 'score' | 'title'
export type DbViewMode = 'table' | 'calendar'

export interface ColumnConfig {
  key: 'source' | 'title' | 'mode' | 'start' | 'deadline' | 'prize' | 'team' | 'where' | 'topics'
  label: string
  on: boolean
}
