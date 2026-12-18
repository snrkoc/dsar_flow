/**
 * The app: sign-in screens until signed in, then the top bar, the page and the
 * "Ask your DPO" button. Pages not moved yet show a placeholder.
 */
import { Box, Center, Loader } from "@mantine/core";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Navigate, Route, Routes, useParams } from "react-router";

import { api, ApiError, type AuthStatus, type Me } from "./api";
import { AcceptInvitation, ResetPassword, takeLinkToken } from "./auth/Links";
import { NoAccountYet, SetupTwoFactor, SignIn } from "./auth/SignIn";
import { AskDpoButton } from "./components/AskDpoButton";
import { activate } from "./i18n";
import { Dashboard } from "./pages/Dashboard";
import { DataFlow } from "./pages/DataFlow";
import { Home as HomePage } from "./pages/Home";
import { NotAllowed, Placeholder } from "./pages/Placeholder";
import { ProcessorsPage } from "./pages/processors/ProcessorsPage";
import { DpiaPage } from "./pages/dpia/DpiaPage";
import { RopaPage } from "./pages/ropa/RopaPage";
import { SECTION_ORDER } from "./labels";
import { SessionProvider, useSession } from "./shell/session";
import { TopBar } from "./shell/TopBar";
import { COLORS } from "./theme";

const ALWAYS = new Set(["account"]); // pages every signed-in person has

/** Pages already moved to the new app; the others show a placeholder. */
const PAGES: Record<string, () => React.JSX.Element> = {
  home: HomePage,
  dashboard: Dashboard,
  "data-flow": DataFlow,
  ropa: RopaPage,
  processors: ProcessorsPage,
  dpia: DpiaPage,
};

function firstPage(menu: Record<string, string[]> | undefined): string {
  for (const key of SECTION_ORDER) {
    const pages = menu?.[key];
    if (pages?.length) return pages[0];
  }
  return "account";
}

function PageRoute() {
  const { page = "" } = useParams();
  const { me, access } = useSession();
  const allowed =
    ALWAYS.has(page) ||
    (page === "platform" && me.platform_admin) ||
    (page === "dpo-inbox" && me.castrum_dpo) ||
    (access?.pages.includes(page) ?? false);
  if (!access && me.organisations.length > 0) return null; // role still loading
  if (!allowed) return <NotAllowed />;
  const Page = PAGES[page];
  return Page ? <Page /> : <Placeholder page={page} />;
}

function Home() {
  const { me, access } = useSession();
  if (!access && me.organisations.length > 0) return null;
  const start = access?.pages.includes("home") ? "home" : firstPage(access?.menu);
  return <Navigate to={`/${start}`} replace />;
}

/** The DPO team does not ask itself; reporters and viewers have no such button either. */
function AskDpo() {
  const { access } = useSession();
  return access?.may_ask_dpo ? <AskDpoButton /> : null;
}

function SignedInApp() {
  return (
    <Box mih="100vh" bg={COLORS.page}>
      <TopBar />
      <Box component="main" maw={1200} mx="auto" px={24} py={28} pb={96}>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/:page" element={<PageRoute />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Box>
      <AskDpo />
    </Box>
  );
}

export function App() {
  const client = useQueryClient();
  const [link, setLink] = useState(takeLinkToken);
  const [wasSignedIn, setWasSignedIn] = useState(false);
  const status = useQuery({ queryKey: ["status"], queryFn: () => api.get<AuthStatus>("/api/auth/status") });
  const me = useQuery({
    queryKey: ["me"],
    queryFn: () => api.get<Me>("/api/me"),
    enabled: status.data?.signed_in === true,
    retry: (count, error) => !(error instanceof ApiError && error.status === 401) && count < 2,
  });

  useEffect(() => {
    if (me.data) {
      activate(me.data.language);
      setWasSignedIn(true);
    }
  }, [me.data]);

  const reload = () => client.invalidateQueries();
  if (link?.kind === "reset") return <ResetPassword token={link.token} onDone={() => setLink(null)} />;
  if (link?.kind === "invite") return <AcceptInvitation token={link.token} onDone={() => setLink(null)} />;
  if (status.isPending || (status.data?.signed_in && me.isPending)) {
    return (
      <Center h="100vh">
        <Loader color="navy" />
      </Center>
    );
  }
  if (status.data && !status.data.accounts_exist) return <NoAccountYet />;
  if (!status.data?.signed_in || !me.data)
    return <SignIn onSignedIn={reload} sessionEnded={wasSignedIn && !status.data?.signed_out} />;
  if (me.data.must_set_up_2fa) return <SetupTwoFactor signedIn onDone={reload} />;
  return (
    <SessionProvider me={me.data}>
      <SignedInApp />
    </SessionProvider>
  );
}
