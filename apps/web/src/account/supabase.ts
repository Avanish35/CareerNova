import { createClient } from '@supabase/supabase-js'

const projectUrl = import.meta.env.VITE_SUPABASE_URL
const publishableKey = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY

export const supabase = projectUrl?.startsWith('https://') && publishableKey?.startsWith('sb_publishable_')
  ? createClient(projectUrl, publishableKey, { auth: { flowType: 'pkce' } })
  : null
