import { useState, type FormEvent } from "react";
import { Alert, Button, Card, TextField } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { navigate } from "../lib/router";

export function SignIn() {
  const auth = useAuth();
  const [mode, setMode] = useState<"in" | "up">("in");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (auth.status === "unconfigured") {
    return <Alert tone="warn">Sign-in is not configured for this deployment. You can still use the calculator on the home page.</Alert>;
  }
  if (auth.status === "signedIn") {
    return <Card><p>Signed in as {auth.email}.</p><Button className="mt-4" onClick={() => navigate("/new")}>Split a receipt</Button></Card>;
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const message = mode === "in" ? await auth.signIn(email, password) : await auth.signUp(email, password);
    setBusy(false);
    if (message) setError(message);
    else if (mode === "up") setNotice("Account created. Check your email if confirmation is required, then sign in.");
    else navigate("/new");
  }

  return (
    <Card className="mx-auto max-w-md">
      <h1 className="font-display text-2xl">{mode === "in" ? "Sign in" : "Create an account"}</h1>
      <form onSubmit={(e) => void submit(e)} className="mt-4 space-y-4">
        <TextField label="Email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <TextField label="Password" type="password" autoComplete={mode === "in" ? "current-password" : "new-password"} required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <Alert tone="error">{error}</Alert>}
        {notice && <Alert tone="ok">{notice}</Alert>}
        <Button type="submit" loading={busy} className="w-full">{mode === "in" ? "Sign in" : "Create account"}</Button>
      </form>
      <button type="button" className="mt-4 text-sm text-muted underline" onClick={() => { setMode(mode === "in" ? "up" : "in"); setError(null); setNotice(null); }}>
        {mode === "in" ? "No account? Create one" : "Have an account? Sign in"}
      </button>
    </Card>
  );
}
