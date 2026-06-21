export interface SavedPlan {
  id: string
  destination: string
  duration_days: number
  cities: string[]
  estimated_total: number
  currency: string
  review_pass: boolean
  version: number
  saved_at: string
}

const STORAGE_KEY = 'voyager_saved_plans'
const MAX_SAVED = 20

export function loadSavedPlans(): SavedPlan[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return []
    return JSON.parse(raw) as SavedPlan[]
  } catch {
    return []
  }
}

export function upsertSavedPlan(plan: SavedPlan) {
  try {
    const existing = loadSavedPlans().filter((p) => p.id !== plan.id)
    const updated = [plan, ...existing].slice(0, MAX_SAVED)
    localStorage.setItem(STORAGE_KEY, JSON.stringify(updated))
  } catch {
    /* ignore quota errors */
  }
}

export function removeSavedPlan(id: string) {
  try {
    const updated = loadSavedPlans().filter((p) => p.id !== id)
    localStorage.setItem(STORAGE_KEY, JSON.stringify(updated))
  } catch {
    /* ignore */
  }
}
