import { useEffect, useRef, useState } from "react";
import { ui } from "../../ui.js";
import VariationsTab from "./VariationsTab.jsx";
import { useWorkflowSettings } from "../../shared/workflow/useWorkflowSettings.js";
import WorkflowSettingsStatus from "../../shared/workflow/WorkflowSettingsStatus.jsx";

/** Hosts Prompt Variations while App continues to own the single global job. */
export default function CreativeWorkspace(props) {
  const variationSettings = useWorkflowSettings("variations");
  const setVariationSettings = variationSettings.update;
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const visible = props.view === "refine";
  const disabled = props.busy || starting;
  // A prompt sent here (from Builder) becomes the reference; a later send replaces it.
  const lastImport = useRef(null);
  useEffect(() => {
    if (props.builderImport && props.builderImport !== lastImport.current && variationSettings.draft) {
      lastImport.current = props.builderImport;
      setVariationSettings({ reference: props.builderImport.prompt, reference_target: props.builderImport.target || null });
    }
  }, [props.builderImport, variationSettings.draft, setVariationSettings]);
  async function generate(operation, payload) {
    if (disabled) return false;
    setStarting(true);
    setError("");
    try {
      await variationSettings.flush();
      return await props.onGenerate(operation, payload);
    } catch (err) {
      setError(err.message);
      return false;
    } finally { setStarting(false); }
  }
  const shared = { ...props, disabled, canGenerate: !props.noEngine,
    targets: props.inputs.target_model[0], lengths: props.inputs.prompt_length[0], onGenerate: generate };
  return <div hidden={!visible}>
    {error && <div className={ui.message} role="alert"><span>{error}</span></div>}
    {variationSettings.draft && variationSettings.record ? <VariationsTab {...shared} preferences={variationSettings}
      disabled={disabled || variationSettings.working} />
      : <WorkflowSettingsStatus settings={variationSettings} label="Variations" />}
  </div>;
}
