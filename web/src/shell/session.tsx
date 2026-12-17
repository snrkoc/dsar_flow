/**
 * Who is signed in (/api/me) and which organisation is open. The open organisation is
 * remembered in this browser only (its id, no personal data); the API checks every access.
 */
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, useState } from "react";

import { api, type Me, type OrgAccess } from "../api";

const ORG_KEY = "castrum.org";

interface Session {
  me: Me;
  orgId: string | null;
  setOrgId: (id: string) => void;
  access: OrgAccess | undefined;
  refresh: () => Promise<void>;
}

const SessionContext = createContext<Session | null>(null);

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error("useSession outside SessionProvider");
  return session;
}

export function SessionProvider({ me, children }: { me: Me; children: React.ReactNode }) {
  const client = useQueryClient();
  const [chosen, setChosen] = useState<string | null>(() => window.localStorage.getItem(ORG_KEY));
  const orgId = me.organisations.some((org) => org.id === chosen) ? chosen : (me.organisations[0]?.id ?? null);
  const accessQuery = useQuery({
    queryKey: ["access", orgId],
    queryFn: () => api.get<OrgAccess>(`/api/orgs/${encodeURIComponent(orgId ?? "")}/access`),
    enabled: orgId !== null,
  });
  const setOrgId = useCallback((id: string) => {
    window.localStorage.setItem(ORG_KEY, id);
    setChosen(id);
  }, []);
  const refresh = useCallback(() => client.invalidateQueries(), [client]);
  const value = useMemo(
    () => ({ me, orgId, setOrgId, access: accessQuery.data, refresh }),
    [me, orgId, setOrgId, accessQuery.data, refresh],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}
