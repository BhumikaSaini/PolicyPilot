"use client";

import Link from "next/link";
import { ShieldCheck, RotateCcw } from "lucide-react";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { resetSession } from "@/lib/api";
import { usePolicyPilotStore } from "@/store/usePolicyPilotStore";
import { useRouter } from "next/navigation";

export function Navbar() {
  const resetStore = usePolicyPilotStore((s) => s.resetStore);
  const router = useRouter();

  async function handleReset() {
    try {
      await resetSession();
      resetStore();
      router.push("/");
    } catch {
      // reset anyway
      resetStore();
      router.push("/");
    }
  }

  return (
    <nav className="sticky top-0 z-50 w-full border-b border-border/50 bg-background/80 backdrop-blur-sm">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4">
        <Link href="/" className="flex items-center gap-2 font-semibold">
          <ShieldCheck className="h-5 w-5 text-primary" />
          <span>PolicyPilot</span>
        </Link>
        <div className="flex items-center gap-2">
          <Button
            variant="ghost"
            size="sm"
            onClick={handleReset}
            className="gap-1.5 text-muted-foreground hover:text-foreground"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Start Over
          </Button>
          <ThemeToggle />
        </div>
      </div>
    </nav>
  );
}
