import { useEffect, useEffectEvent, useRef, useState } from "react";
import { datasetConfirmationPayload, nextDatasetSeed } from "./datasetState.js";
import { useDatasetConfirmation } from "./useDatasetConfirmation.js";
import { finishedSend } from "./DatasetRunPages.jsx";

/** Dataset requests and job projections; editable-draft revisions stay in useWorkflowSettings. */
export function useDatasetWorkflow({ preferences, job, busy, active, noEngine, director,
  onGenerate, onSendToComfyUI }) {
  const { draft, update } = preferences;
  const [error, setError] = useState("");
  const confirmationFlow = useDatasetConfirmation({ draft, job, busy, onGenerate,
    onConfirm: async (item) => {
      const accepted = await onGenerate("dataset/v2/confirm", datasetConfirmationPayload(item));
      if (accepted) update({ seed: item.input.seed });
      return accepted;
    }, setError });
  const datasetJob = ["dataset_understanding", "dataset_v2_scenes"].includes(job?.kind);
  const workflowActive = datasetJob && active;
  const disabled = busy || preferences.working || !!confirmationFlow.confirmation;
  const guidedLines = draft?.inputs.split("\n").filter((line) => line.trim()).length || 0;
  const sourceReady = draft?.source_mode !== "guided" || guidedLines > 0;
  const canPlanScenes = draft && !disabled && !noEngine && !preferences.conflict &&
    draft.subject.trim() && sourceReady;
  const canWrite = canPlanScenes && !!director;

  useEffect(() => {
    if (!datasetJob || !["failed", "interrupted"].includes(job.status)) return;
    setError(`${job.kind === "dataset_understanding" ? "Request analysis" : "Dataset generation"} failed. ${job.error || "The prompt engine did not return a usable result."}`);
  }, [datasetJob, job?.id, job?.revision, job?.status, job?.kind, job?.error]);

  // A run is handed to ComfyUI once, when it finishes with the switch on; turning the switch on later sends nothing.
  const { run } = confirmationFlow;
  const handledRun = useRef("");
  const sendFinishedRun = useEffectEvent((finished) => {
    const { prompts, aspect, details } = finishedSend(finished);
    if (draft?.send_to_comfyui && prompts.length) void onSendToComfyUI(prompts, { aspect, details });
  });
  useEffect(() => {
    if (run?.status !== "done" || handledRun.current === run.jobId) return;
    handledRun.current = run.jobId;
    sendFinishedRun(run);
  }, [run]);

  // Each batch is understood first, then writes scenes, and prompts unless scenes only was chosen.
  function generateDataset() {
    if (!canWrite) return;
    confirmationFlow.requestConfirmation("dataset", {}, { ...draft, seed: nextDatasetSeed(draft) });
  }

  function generateScenes() {
    if (!canPlanScenes) return;
    confirmationFlow.requestConfirmation("dataset/scenes", {}, { ...draft, seed: nextDatasetSeed(draft) });
  }

  return { error, workflowActive, disabled, ...confirmationFlow,
    guidedLines, canPlanScenes, canWrite, generateDataset, generateScenes };
}
