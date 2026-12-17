"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { naijaApi, type Me, type PublicConfig } from "@/lib/naija/api";

interface NaijaState {
  me: Me | null;
  config: PublicConfig | null;
  loading: boolean;
  error: string;
  refresh: () => Promise<void>;
}

const Ctx = createContext<NaijaState>({
  me: null,
  config: null,
  loading: true,
  error: "",
  refresh: async () => {},
});

export function NaijaProvider({ children, requireLogin = true }: { children: React.ReactNode; requireLogin?: boolean }) {
  const [me, setMe] = useState<Me | null>(null);
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const cfg = await naijaApi.config();
      setConfig(cfg);
      if (requireLogin) setMe(await naijaApi.me());
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load your account.");
    } finally {
      setLoading(false);
    }
  }, [requireLogin]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return <Ctx.Provider value={{ me, config, loading, error, refresh }}>{children}</Ctx.Provider>;
}

export function useNaija(): NaijaState {
  return useContext(Ctx);
}
