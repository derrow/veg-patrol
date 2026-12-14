import Link from "next/link";
import HqOverview from "@/components/HqOverview";
import { getHqSnapshot } from "@/lib/data";
import { isSupabaseConfigured } from "@/lib/env";

export const dynamic = "force-dynamic";

export default async function HqPage() {
  const { source, user, ...data } = await getHqSnapshot();
  return (
    <main className="flex flex-1 flex-col">
      <header className="flex items-center gap-3 bg-stone-900 px-4 py-3 text-stone-100">
        <h1 className="text-lg font-semibold">Veg Patrol · veg HQ</h1>
        {source === "demo" && (
          <span className="rounded bg-amber-400/90 px-2 py-0.5 text-xs font-medium text-stone-900">
            Demo data (simulated)
          </span>
        )}
        <nav className="ml-auto text-sm">
          {user ? (
            <form action="/auth/signout" method="post" className="flex items-center gap-3">
              <span className="text-stone-400">
                {user.email} · {user.role ?? "no role"}
              </span>
              <button className="underline">Sign out</button>
            </form>
          ) : isSupabaseConfigured ? (
            <Link href="/login" className="underline">
              Sign in
            </Link>
          ) : null}
        </nav>
      </header>
      <HqOverview data={data} />
    </main>
  );
}
