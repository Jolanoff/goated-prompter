import { useEffect, useRef, useState } from "react";
import { ui } from "../../ui.js";
import { useWorkspace } from "./useWorkspace.js";
import RefineTab from "./RefineTab.jsx";
import VariationsTab from "./VariationsTab.jsx";
import { PromptText } from "../../shared/workflow/WorkflowControls.jsx";
import { useWorkflowSettings } from "../../shared/workflow/useWorkflowSettings.js";
import WorkflowSettingsStatus from "../../shared/workflow/WorkflowSettingsStatus.jsx";

const headings = {
  refine: ["Refine your prompt", "Paste a prompt or send one from Builder, then describe what to refine."],
  variations: ["Prompt variations", "Give one good reference prompt and say what should change. Each variation starts from the reference."],
};

/** Hosts Refine and its Variations mode while App continues to own the single global job. */
export default function CreativeWorkspace(props) {
  const workspace = useWorkspace(props.job, props.onReceiveJob);
  const refineSettings = useWorkflowSettings("refine");
  const variationSettings = useWorkflowSettings("variations");
  const setVariationSettings = variationSettings.update;
  const [starting, setStarting] = useState(false);
  const visible = props.view === "refine";
  const mode = variationSettings.draft?.active ? "variations" : "refine";
  const current = workspace.snapshot?.versions.find((version) => version.id === workspace.snapshot.current_id);
  const disabled = props.busy || workspace.pending || starting;
  // A prompt sent to Refine (from Builder or a variation card) opens the Refine mode.
  const lastImport = useRef(props.builderImport);
  useEffect(() => {
    if (props.builderImport && props.builderImport !== lastImport.current) {
      lastImport.current = props.builderImport;
      setVariationSettings({ active: false });
    }
  }, [props.builderImport, setVariationSettings]);
  async function generate(operation, payload) {
    if (disabled || (operation === "refine" && !workspace.snapshot)) return false;
    setStarting(true);
    workspace.setError("");
    try {
      await (operation === "variations" ? variationSettings : refineSettings).flush();
      return await props.onGenerate(operation, operation === "variations" ? payload
        : { ...payload, revision: payload.revision ?? workspace.snapshot.revision });
    } catch (err) {
      if (err.status === 409 && operation === "refine") await workspace.refresh();
      workspace.setError(err.message);
      return false;
    } finally { setStarting(false); }
  }
  const shared = { ...props, workspace, current, disabled, canGenerate: !props.noEngine,
    targets: props.inputs.target_model[0], lengths: props.inputs.prompt_length[0], onGenerate: generate };
  const [title, subtitle] = headings[mode];
  return <div hidden={!visible}>
    <div className={ui.pageHeading}>
      <div><h2>{title}</h2><p>{subtitle}</p></div>
      <div className="mode-switch" role="tablist" aria-label="Refine mode">
        {[["refine", "Refine"], ["variations", "Variations"]].map(([key, label]) => <button key={key} role="tab"
          aria-selected={mode === key} className={ui.button} disabled={!variationSettings.draft}
          onClick={() => setVariationSettings({ active: key === "variations" })}>{label}</button>)}
      </div>
    </div>
    {workspace.error && <div className={ui.message} role="alert"><span>{workspace.error}</span>
      <button className={ui.retryButton} onClick={async () => { if (await workspace.refresh()) workspace.setError(""); }}>Refresh workspace</button>
    </div>}
    {props.job?.result?.recovery_prompt && <section className={`${ui.panel} mb-5`}>
      <h3 className="mb-3 font-bold">Recovered result — not saved</h3>
      <PromptText text={props.job.result.recovery_prompt} label="Recovered prompt" />
      <button className={`${ui.button} mt-3`} onClick={() => props.onCopy(props.job.result.recovery_prompt)}>Copy recovered prompt</button>
    </section>}
    <div className={ui.workflowStatus}>
      <span>{props.noEngine ? "Choose a prompt engine in Builder or Settings to generate." : `Engine: ${props.engineLabel}`}</span>
      <span role="status">{props.active ? props.job.status === "cancelling" ? "Ending generation…" : props.job.progress || "Generating prompt…" : workspace.pending ? "Saving…" : "Ready"}</span>
      {props.active && <button className={ui.button} onClick={props.onCancel} disabled={props.job.status === "cancelling"}>
        {mode === "variations" ? "Stop generation" : "End generation"}</button>}
    </div>
    {/* A Variations settings failure stays reachable while its mode cannot be opened. */}
    {mode !== "variations" && variationSettings.error && <WorkflowSettingsStatus settings={variationSettings} label="Variations" />}
    <div hidden={mode !== "refine"}>
      {!workspace.snapshot ? <div className={ui.emptyState}><h2>Loading Refine</h2><p>Your prompt will appear here.</p></div> : <>
        <WorkflowSettingsStatus settings={refineSettings} label="Refine" />
        {refineSettings.draft && <RefineTab {...shared} preferences={refineSettings} disabled={disabled || refineSettings.working} />}
      </>}
    </div>
    <div hidden={mode !== "variations"}>
      <WorkflowSettingsStatus settings={variationSettings} label="Variations" />
      {variationSettings.draft && variationSettings.record && <VariationsTab {...shared} preferences={variationSettings}
        disabled={disabled || variationSettings.working}
        onRefine={(prompt) => props.onNavigate("refine", prompt)} />}
    </div>
  </div>;
}
