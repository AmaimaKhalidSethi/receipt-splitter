import { ApiStatus } from "./components/ApiStatus";
import { useApiHealth } from "./hooks/useApiHealth";

export default function App() {
  const status = useApiHealth();
  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col justify-center gap-4 px-6">
      <h1 className="text-3xl font-semibold tracking-tight">Receipt Splitter &amp; Giveaway Box</h1>
      <p className="text-zinc-400">
        Split a receipt fairly. Every leftover paisa goes to the Giveaway Box.
      </p>
      <ApiStatus status={status} />
    </main>
  );
}
