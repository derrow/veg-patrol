"use client";

import { useState } from "react";
import { createClient } from "@/lib/supabase/client";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [error, setError] = useState<string | null>(null);
  const supabase = createClient();

  if (!supabase) {
    return <p className="p-8">Sign-in is off: this deploy runs on demo data without a database.</p>;
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setState("sending");
    const { error } = await supabase!.auth.signInWithOtp({
      email,
      options: { emailRedirectTo: `${window.location.origin}/auth/callback` },
    });
    if (error) {
      setError(error.message);
      setState("error");
    } else setState("sent");
  }

  return (
    <main className="mx-auto mt-24 w-full max-w-sm rounded-lg border border-stone-200 bg-white p-6">
      <h1 className="mb-4 text-lg font-semibold">Sign in to Veg Patrol</h1>
      {state === "sent" ? (
        <p>Check your email for a sign-in link.</p>
      ) : (
        <form onSubmit={onSubmit} className="flex flex-col gap-3">
          <label className="text-sm" htmlFor="email">
            Work email
          </label>
          <input
            id="email"
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="rounded border border-stone-300 px-3 py-2"
          />
          <button disabled={state === "sending"} className="rounded bg-stone-900 px-3 py-2 text-white">
            {state === "sending" ? "Sending…" : "Email me a link"}
          </button>
          {error && <p className="text-sm text-red-700">{error}</p>}
        </form>
      )}
    </main>
  );
}
