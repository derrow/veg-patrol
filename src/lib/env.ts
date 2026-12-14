/**
 * Supabase is optional at runtime. Without these env vars the app runs in
 * demo mode on the bundled simulated dataset, which is what the public demo
 * deploy uses until a Supabase project is connected.
 */
export const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL ?? "";
export const supabasePublishableKey =
  process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ??
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ??
  "";

export const isSupabaseConfigured = Boolean(supabaseUrl && supabasePublishableKey);
