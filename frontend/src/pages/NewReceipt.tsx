import { useReducer } from "react";
import { StepIndicator } from "../components/ui";
import type { Draft, Receipt, SavedSplit } from "../types/api";
import { ParticipantsStep } from "../wizard/ParticipantsStep";
import { ProcessingStep } from "../wizard/ProcessingStep";
import { ResultStep } from "../wizard/ResultStep";
import { EMPTY_DRAFT, ReviewStep } from "../wizard/ReviewStep";
import { UploadStep } from "../wizard/UploadStep";

type State =
  | { step: "upload" }
  | { step: "processing"; jobId: string }
  | { step: "review"; draft: Draft }
  | { step: "participants"; receipt: Receipt }
  | { step: "result"; receipt: Receipt; saved: SavedSplit };
type Action =
  | { type: "uploaded"; jobId: string }
  | { type: "drafted"; draft: Draft }
  | { type: "confirmed"; receipt: Receipt }
  | { type: "saved"; saved: SavedSplit }
  | { type: "reset" };

// Browser state holds only transient, UNTRUSTED data (draft, edits). Everything authoritative
// (confirmed receipt, split, balances) comes back from the server and is persisted there.
function reducer(state: State, a: Action): State {
  switch (a.type) {
    case "uploaded": return { step: "processing", jobId: a.jobId };
    case "drafted": return { step: "review", draft: a.draft };
    case "confirmed": return { step: "participants", receipt: a.receipt };
    case "saved": return state.step === "participants" ? { step: "result", receipt: state.receipt, saved: a.saved } : state;
    case "reset": return { step: "upload" };
  }
}

const STEPS = ["Upload", "Review", "Participants", "Result"];
const INDEX = { upload: 0, processing: 0, review: 1, participants: 2, result: 3 } as const;

export function NewReceipt() {
  const [state, dispatch] = useReducer(reducer, { step: "upload" });
  const manual = () => dispatch({ type: "drafted", draft: EMPTY_DRAFT });
  return (
    <div>
      <StepIndicator steps={STEPS} current={INDEX[state.step]} />
      {state.step === "upload" && <UploadStep onUploaded={(jobId) => dispatch({ type: "uploaded", jobId })} onManual={manual} />}
      {state.step === "processing" && (
        <ProcessingStep jobId={state.jobId} onDone={(draft) => dispatch({ type: "drafted", draft })} onRetry={() => dispatch({ type: "reset" })} onManual={manual} />
      )}
      {state.step === "review" && <ReviewStep draft={state.draft} onConfirmed={(receipt) => dispatch({ type: "confirmed", receipt })} />}
      {state.step === "participants" && <ParticipantsStep receipt={state.receipt} onSaved={(saved) => dispatch({ type: "saved", saved })} />}
      {state.step === "result" && <ResultStep receipt={state.receipt} saved={state.saved} onAnother={() => dispatch({ type: "reset" })} />}
    </div>
  );
}
