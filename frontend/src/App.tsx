import type { ReactNode } from "react";
import { Layout } from "./components/Layout";
import { Alert, Spinner } from "./components/ui";
import { AuthProvider, useAuth } from "./hooks/useAuth";
import { navigate, useRoute } from "./lib/router";
import { Giveaway } from "./pages/Giveaway";
import { History } from "./pages/History";
import { Landing } from "./pages/Landing";
import { NewReceipt } from "./pages/NewReceipt";
import { SignIn } from "./pages/SignIn";

/** UX gate only: the API enforces authentication and ownership on every request regardless. */
function RequireAuth({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  if (status === "loading") return <Spinner label="Checking your session…" />;
  if (status === "unconfigured") return <Alert tone="warn">Accounts are not configured for this deployment, so saving is unavailable.</Alert>;
  if (status === "signedOut") {
    return (
      <Alert tone="info">
        Please <a href="#/signin" className="underline" onClick={() => navigate("/signin")}>sign in</a> to continue.
      </Alert>
    );
  }
  return <>{children}</>;
}

function Routes() {
  const route = useRoute();
  return (
    <Layout route={route}>
      {route === "/" && <Landing />}
      {route === "/signin" && <SignIn />}
      {route === "/new" && <RequireAuth><NewReceipt /></RequireAuth>}
      {route === "/history" && <RequireAuth><History /></RequireAuth>}
      {route === "/giveaway" && <RequireAuth><Giveaway /></RequireAuth>}
    </Layout>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <Routes />
    </AuthProvider>
  );
}
